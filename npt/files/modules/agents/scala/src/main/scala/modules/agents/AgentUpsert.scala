//> using scala "3.5.2"
//> using dep "com.lihaoyi::ujson:4.0.2"
//> using dep "org.postgresql:postgresql:42.7.5"
//> using dep "org.yaml:snakeyaml:2.3"

package modules.agents

import java.nio.file.{Files, Path, Paths}
import java.sql.DriverManager
import org.yaml.snakeyaml.Yaml
import scala.jdk.CollectionConverters.*
import scala.util.Using

case class AgentDefinition(
  slug: String,
  name: String,
  description: String,
  defaultModel: String,
  prompt: String,
  outputSchema: String,
  metadata: String
)

object AgentUpsert:
  private def yamlValue(value: Object): ujson.Value = value match
    case null => ujson.Null
    case map: java.util.Map[?, ?] =>
      ujson.Obj.from(map.asScala.map((key, item) => key.toString -> yamlValue(item.asInstanceOf[Object])))
    case values: java.util.List[?] => ujson.Arr.from(values.asScala.map(item => yamlValue(item.asInstanceOf[Object])))
    case value: java.lang.Boolean => ujson.Bool(value)
    case value: java.lang.Number => ujson.Num(value.doubleValue())
    case value => ujson.Str(value.toString)

  private def child(root: Path, value: String): Path =
    val target = root.resolve(value).normalize().toAbsolutePath
    if !target.startsWith(root.toAbsolutePath) then
      throw IllegalArgumentException(s"Agent resource escapes agents directory: $value")
    target

  def load(catalogPath: Path): Seq[AgentDefinition] =
    val yaml = Yaml().load[java.util.Map[String, Object]](Files.readString(catalogPath))
    if yaml.get("version").toString != "1" then throw IllegalArgumentException("Unsupported agents catalog version")
    val root = catalogPath.toAbsolutePath.getParent
    val agents = yaml.get("agents").asInstanceOf[java.util.Map[String, java.util.Map[String, Object]]]
    agents.asScala.toSeq.map { (slug, fields) =>
      val prompt = Files.readString(child(root, fields.get("prompt").toString)).trim
      val schema = ujson.read(Files.readString(child(root, fields.get("structured_output_schema").toString)))
      val validSchema = schema.obj.get("type").exists(_.str == "json_schema") &&
        schema.obj.get("json_schema").exists(value => Seq("name", "strict", "schema").forall(value.obj.contains))
      if !validSchema then
        throw IllegalArgumentException(s"Invalid OpenRouter structured output schema for $slug")
      val metadata = Option(fields.get("metadata"))
        .map(value => yamlValue(value).render())
        .getOrElse("{}")
      AgentDefinition(slug, fields.get("name").toString, fields.get("description").toString,
        fields.get("default_model").toString, prompt, schema.render(), metadata)
    }

  def upsert(databaseUrl: String, agents: Seq[AgentDefinition]): Int =
    Using.resource(DriverManager.getConnection(databaseUrl)) { connection =>
      connection.setAutoCommit(false)
      try
        agents.foreach { agent =>
          val modelId = Using.resource(connection.prepareStatement("""
            INSERT INTO "ai"."model" (provider_id,name,metadata) VALUES (?,?,'{}'::jsonb)
            ON CONFLICT (provider_id) DO UPDATE SET deleted_at=NULL RETURNING id
          """)) { statement =>
            statement.setString(1, agent.defaultModel); statement.setString(2, agent.defaultModel)
            val result = statement.executeQuery(); result.next(); result.getInt(1)
          }
          Using.resource(connection.prepareStatement("""
            INSERT INTO "ai"."agent" (slug,name,description,default_model_id,prompt,structured_output_schema,metadata)
            VALUES (?,?,?,?,?,?::jsonb,?::jsonb)
            ON CONFLICT (slug) DO UPDATE SET name=EXCLUDED.name, description=EXCLUDED.description,
              default_model_id=EXCLUDED.default_model_id, prompt=EXCLUDED.prompt,
              structured_output_schema=EXCLUDED.structured_output_schema, metadata=EXCLUDED.metadata,
              updated_at=now(), deleted_at=NULL
          """)) { statement =>
            statement.setString(1, agent.slug); statement.setString(2, agent.name)
            statement.setString(3, agent.description); statement.setInt(4, modelId)
            statement.setString(5, agent.prompt); statement.setString(6, agent.outputSchema)
            statement.setString(7, agent.metadata); statement.executeUpdate()
          }
        }
        connection.commit()
      catch
        case error: Throwable => connection.rollback(); throw error
    }
    agents.size

  def main(args: Array[String]): Unit =
    val catalog = Paths.get(sys.env.getOrElse("AGENTS_CATALOG", "agents/agents.yaml"))
    println(s"Agents synchronized: ${upsert(sys.env("DATABASE_URL"), load(catalog))}")

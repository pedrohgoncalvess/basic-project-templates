//> using scala "3.5.2"
//> using dep "com.lihaoyi::ujson:4.0.2"
//> using dep "org.postgresql:postgresql:42.7.5"

package modules.openrouter

import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}
import java.sql.{Connection, DriverManager, PreparedStatement, Types}
import scala.util.Using

object OpenRouterModelSync:
  private val modelsUrl = "https://openrouter.ai/api/v1/models"
  private val priceFields = Seq(
    "prompt", "completion", "request", "image", "web_search",
    "internal_reasoning", "input_cache_read", "input_cache_write"
  )

  private def fetchModels(apiKey: Option[String]): Seq[ujson.Value] =
    val builder = HttpRequest.newBuilder(URI.create(modelsUrl))
      .header("Accept", "application/json")
      .header("User-Agent", "npt-openrouter-sync/1.0")
    apiKey.filter(_.nonEmpty).foreach(key => builder.header("Authorization", s"Bearer $key"))
    val response = HttpClient.newHttpClient().send(
      builder.GET().build(), HttpResponse.BodyHandlers.ofString()
    )
    if response.statusCode() / 100 != 2 then
      throw RuntimeException(s"OpenRouter returned HTTP ${response.statusCode()}")
    ujson.read(response.body())("data").arr.toSeq

  private def string(model: ujson.Value, key: String): Option[String] =
    model.obj.get(key).filter(_ != ujson.Null).map(_.str)

  private def json(model: ujson.Value, key: String, fallback: String = "{}") =
    model.obj.get(key).filter(_ != ujson.Null).map(_.render()).getOrElse(fallback)

  private def setNullable(statement: PreparedStatement, index: Int, value: Option[String]): Unit =
    value.fold(statement.setNull(index, Types.VARCHAR))(statement.setString(index, _))

  private def upsertModel(connection: Connection, model: ujson.Value): Int =
    val sql = """
      INSERT INTO "ai"."model" (
        provider_id, canonical_slug, name, description, context_length,
        architecture, top_provider, per_request_limits, supported_parameters, metadata
      ) VALUES (?, ?, ?, ?, ?, ?::jsonb, ?::jsonb, ?::jsonb, ?, ?::jsonb)
      ON CONFLICT (provider_id) DO UPDATE SET
        canonical_slug=EXCLUDED.canonical_slug, name=EXCLUDED.name,
        description=EXCLUDED.description, context_length=EXCLUDED.context_length,
        architecture=EXCLUDED.architecture, top_provider=EXCLUDED.top_provider,
        per_request_limits=EXCLUDED.per_request_limits,
        supported_parameters=EXCLUDED.supported_parameters, metadata=EXCLUDED.metadata,
        updated_at=now(), deleted_at=NULL
      RETURNING id
    """
    Using.resource(connection.prepareStatement(sql)) { statement =>
      statement.setString(1, model("id").str)
      setNullable(statement, 2, string(model, "canonical_slug"))
      statement.setString(3, string(model, "name").getOrElse(model("id").str))
      setNullable(statement, 4, string(model, "description"))
      model.obj.get("context_length").filter(_ != ujson.Null) match
        case Some(value) => statement.setInt(5, value.num.toInt)
        case None => statement.setNull(5, Types.INTEGER)
      statement.setString(6, json(model, "architecture"))
      statement.setString(7, json(model, "top_provider"))
      statement.setString(8, json(model, "per_request_limits", "null"))
      val supported = model.obj.get("supported_parameters")
        .map(_.arr.map(value => value.str.asInstanceOf[Object]).toArray).getOrElse(Array.empty[Object])
      statement.setArray(9, connection.createArrayOf("text", supported))
      statement.setString(10, model.render())
      val result = statement.executeQuery()
      result.next()
      result.getInt(1)
    }

  private def upsertPrice(connection: Connection, modelId: Int, model: ujson.Value): Unit =
    val pricing = model.obj.get("pricing").map(_.obj).getOrElse(collection.mutable.LinkedHashMap.empty)
    val values = priceFields.map(field => pricing.get(field).filter(_ != ujson.Null).map(_.str))
    val closeSql = """
      UPDATE "ai"."model_price" SET deleted_at=now()
      WHERE model_id=? AND deleted_at IS NULL AND
        ROW(prompt,completion,request,image,web_search,internal_reasoning,input_cache_read,input_cache_write)
        IS DISTINCT FROM ROW(?::numeric,?::numeric,?::numeric,?::numeric,?::numeric,?::numeric,?::numeric,?::numeric)
    """
    Using.resource(connection.prepareStatement(closeSql)) { statement =>
      statement.setInt(1, modelId)
      values.zipWithIndex.foreach((value, index) => setNullable(statement, index + 2, value))
      statement.executeUpdate()
    }
    val insertSql = """
      INSERT INTO "ai"."model_price" (model_id,prompt,completion,request,image,web_search,internal_reasoning,input_cache_read,input_cache_write)
      SELECT ?,?,?,?,?,?,?,?,? WHERE NOT EXISTS (
        SELECT 1 FROM "ai"."model_price" WHERE model_id=? AND deleted_at IS NULL
      )
    """
    Using.resource(connection.prepareStatement(insertSql)) { statement =>
      statement.setInt(1, modelId)
      values.zipWithIndex.foreach((value, index) => setNullable(statement, index + 2, value))
      statement.setInt(10, modelId)
      statement.executeUpdate()
    }

  def syncOnce(databaseUrl: String, apiKey: Option[String] = None): Int =
    val models = fetchModels(apiKey)
    var synchronized = 0
    Using.resource(DriverManager.getConnection(databaseUrl)) { connection =>
      connection.setAutoCommit(false)
      try
        val registered = Using.resource(connection.prepareStatement(
          "SELECT provider_id FROM \"ai\".\"model\" WHERE deleted_at IS NULL"
        )) { statement =>
          val result = statement.executeQuery()
          val values = collection.mutable.Set.empty[String]
          while result.next() do values += result.getString(1)
          values.toSet
        }
        val selected = models.filter(model => registered.contains(model("id").str))
        selected.foreach { model =>
          val modelId = upsertModel(connection, model)
          upsertPrice(connection, modelId, model)
        }
        synchronized = selected.size
        connection.commit()
      catch
        case error: Throwable =>
          connection.rollback()
          throw error
    }
    synchronized

  def main(args: Array[String]): Unit =
    val databaseUrl = sys.env("DATABASE_URL")
    val apiKey = sys.env.get("OPENROUTER_API_KEY")
    val interval = sys.env.get("OPENROUTER_SYNC_INTERVAL_SECONDS").map(_.toLong).getOrElse(3600L)
    while true do
      try println(s"OpenRouter catalog synchronized: ${syncOnce(databaseUrl, apiKey)} models")
      catch case error: Throwable => System.err.println(s"OpenRouter synchronization failed: ${error.getMessage}")
      Thread.sleep(interval * 1000L)

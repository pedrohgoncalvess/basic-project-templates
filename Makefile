APP_NAME := npt
DIST_DIR := dist
UV ?= uv
PYINSTALLER := $(UV) run python -m PyInstaller

ifeq ($(OS),Windows_NT)
    EXECUTABLE := $(DIST_DIR)\$(APP_NAME).exe
else
    EXECUTABLE := $(DIST_DIR)/$(APP_NAME)
    INSTALL_DIR ?= $(HOME)/.local/bin
    UNAME_S := $(shell uname -s)
    ifeq ($(UNAME_S),Darwin)
        PATH_PROFILE ?= $(HOME)/.zprofile
    else
        PATH_PROFILE ?= $(HOME)/.profile
    endif
endif

.PHONY: help build install add-to-path uninstall clean

help:
	@echo "Available targets:"
	@echo "  make build        - Build the npt executable for the current OS"
	@echo "  make install      - Build, install and add npt to the user PATH"
	@echo "  make add-to-path  - Add the npt installation directory to PATH"
	@echo "  make uninstall    - Remove the installed npt executable"
	@echo "  make clean        - Remove local build artifacts"

build:
	$(PYINSTALLER) --noconfirm --clean --onefile --name $(APP_NAME) --add-data "npt/files:npt/files" --add-data "npt/templates/main.yaml:npt/templates" --add-data "npt/modules/main.yaml:npt/modules" npt/__main__.py

ifeq ($(OS),Windows_NT)
install: build
	@powershell -NoProfile -ExecutionPolicy Bypass -Command "$$installDir = Join-Path $$env:LOCALAPPDATA 'Programs\npt\bin'; New-Item -ItemType Directory -Force -Path $$installDir | Out-Null; Copy-Item -Force '$(EXECUTABLE)' (Join-Path $$installDir 'npt.exe')"
	@$(MAKE) --no-print-directory add-to-path
	@echo npt installed. Open a new terminal and run: npt --help

add-to-path:
	@powershell -NoProfile -ExecutionPolicy Bypass -Command "$$installDir = Join-Path $$env:LOCALAPPDATA 'Programs\npt\bin'; $$userPath = [Environment]::GetEnvironmentVariable('Path', 'User'); $$entries = @($$userPath -split ';') | ForEach-Object { $$_.TrimEnd('\') }; if ($$entries -notcontains $$installDir.TrimEnd('\')) { if ([string]::IsNullOrWhiteSpace($$userPath)) { $$newPath = $$installDir } else { $$newPath = $$userPath.TrimEnd(';') + ';' + $$installDir }; [Environment]::SetEnvironmentVariable('Path', $$newPath, 'User'); Write-Host "Added $$installDir to the user PATH." } else { Write-Host "$$installDir is already in the user PATH." }"

uninstall:
	@powershell -NoProfile -ExecutionPolicy Bypass -Command "$$executable = Join-Path $$env:LOCALAPPDATA 'Programs\npt\bin\npt.exe'; if (Test-Path $$executable) { Remove-Item -Force $$executable; Write-Host 'npt executable removed.' } else { Write-Host 'npt is not installed.' }"
else
install: build
	@mkdir -p "$(INSTALL_DIR)"
	@cp "$(EXECUTABLE)" "$(INSTALL_DIR)/$(APP_NAME)"
	@chmod +x "$(INSTALL_DIR)/$(APP_NAME)"
	@$(MAKE) --no-print-directory add-to-path
	@echo "npt installed. Open a new terminal and run: npt --help"

add-to-path:
	@touch "$(PATH_PROFILE)"
	@grep -Fqx 'export PATH="$(INSTALL_DIR):$$PATH" # npt' "$(PATH_PROFILE)" || printf '\n%s\n' 'export PATH="$(INSTALL_DIR):$$PATH" # npt' >> "$(PATH_PROFILE)"
	@echo "$(INSTALL_DIR) is configured in $(PATH_PROFILE)."

uninstall:
	@if [ -f "$(INSTALL_DIR)/$(APP_NAME)" ]; then \
		rm "$(INSTALL_DIR)/$(APP_NAME)"; \
		echo "npt executable removed."; \
	else \
		echo "npt is not installed."; \
	fi
endif

clean:
	$(UV) run python -c "import pathlib, shutil; [shutil.rmtree(path, ignore_errors=True) for path in ('build', 'dist')]; pathlib.Path('npt.spec').unlink(missing_ok=True)"

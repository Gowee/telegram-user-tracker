{
  description = "Telegram User Tracker";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs =
    { self
    , nixpkgs
    , flake-utils
    ,
    }:
    flake-utils.lib.eachDefaultSystem
      (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          pythonPackages = pkgs.python3Packages;

          telegram-user-tracker = pythonPackages.buildPythonApplication {
            pname = "telegram-user-tracker";
            version = "0.3.0";
            pyproject = true;

            src = ./.;

            build-system = [ pythonPackages.hatchling ];

            dependencies = with pythonPackages; [
              telethon
              cryptg
              python-dateutil
            ];

            nativeCheckInputs = with pythonPackages; [
              pytestCheckHook
            ];

            pythonImportsCheck = [
              "telegram_user_tracker"
              "telegram_user_tracker.models"
            ];

            meta = with pkgs.lib; {
              description = "Track Telegram user accounts persistently across deletion and recreation";
              homepage = "https://github.com/Gowee/telegram-user-tracker";
              mainProgram = "telegram-user-tracker";
            };
          };
        in
        {
          packages = {
            default = telegram-user-tracker;
            inherit telegram-user-tracker;
          };

          devShells.default = pkgs.mkShell {
            packages = [
              pkgs.uv
              pkgs.python3
              pythonPackages.pytest
              pythonPackages.black
            ];
          };
        }
      )
    // {
      overlays.default = final: prev: {
        telegram-user-tracker = self.packages.${prev.stdenv.hostPlatform.system}.default;
      };

      nixosModules.default =
        { config
        , lib
        , pkgs
        , ...
        }:
        let
          cfg = config.services.telegram-user-tracker;
        in
        {
          options.services.telegram-user-tracker = {
            enable = lib.mkEnableOption "Telegram User Tracker";

            package = lib.mkOption {
              type = lib.types.package;
              default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
              description = "The telegram-user-tracker package to run.";
            };

            environmentFile = lib.mkOption {
              type = lib.types.nullOr lib.types.path;
              default = null;
              description = "Path to environment file containing API_ID, API_HASH, REPORT_CHANNEL, ROOT_ADMIN, etc.";
            };

            user = lib.mkOption {
              type = lib.types.str;
              default = "tut";
              description = "System user to run the service under.";
            };

            group = lib.mkOption {
              type = lib.types.str;
              default = "tut";
              description = "System group to run the service under.";
            };

            stateDirName = lib.mkOption {
              type = lib.types.str;
              default = "tut";
              description = "StateDirectory name under /var/lib/ for storing anon.session.";
            };
          };

          config = lib.mkIf cfg.enable {
            users.users.${cfg.user} = lib.mkIf (cfg.user == "tut") {
              isSystemUser = true;
              group = cfg.group;
            };
            users.groups.${cfg.group} = lib.mkIf (cfg.group == "tut") { };

            systemd.services.telegram-user-tracker = {
              description = "Telegram User Tracker";
              after = [ "network-online.target" ];
              wants = [ "network-online.target" ];
              wantedBy = [ "multi-user.target" ];

              environment = {
                SESSION_NAME = "/var/lib/${cfg.stateDirName}/anon.session";
              };

              serviceConfig = {
                ExecStart = lib.getExe cfg.package;
                User = cfg.user;
                Group = cfg.group;
                StateDirectory = cfg.stateDirName;
                StateDirectoryMode = "0700";
                WorkingDirectory = "/var/lib/${cfg.stateDirName}";
                EnvironmentFile = lib.mkIf (cfg.environmentFile != null) cfg.environmentFile;
                Restart = "on-failure";
                RestartSec = "30s";

                NoNewPrivileges = true;
                PrivateTmp = true;
                PrivateDevices = true;
                ProtectSystem = "strict";
                ProtectHome = true;
                ProtectKernelTunables = true;
                ProtectKernelModules = true;
                ProtectControlGroups = true;
                CapabilityBoundingSet = "";
                RestrictAddressFamilies = [
                  "AF_INET"
                  "AF_INET6"
                  "AF_UNIX"
                ];
                RestrictNamespaces = true;
                LockPersonality = true;
                RestrictRealtime = true;
              };
            };
          };
        };
    };
}

{
  description = "The Universal Gungi Interface (UGI): its text, schemas and shared tests";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;

      forEachSystem =
        make:
        lib.genAttrs [
          "x86_64-linux"
          "aarch64-linux"
          "x86_64-darwin"
          "aarch64-darwin"
        ] (system: make nixpkgs.legacyPackages.${system});

      python = pkgs: pkgs.python3.withPackages (packages: [ packages.jsonschema ]);

      # For the tools themselves.
      linters = pkgs: [
        pkgs.actionlint
        pkgs.biome
        pkgs.nixfmt
        pkgs.ruff
      ];
    in
    {
      devShells = forEachSystem (pkgs: {
        default = pkgs.mkShellNoCC {
          packages = [
            (python pkgs)
            pkgs.gitleaks
            pkgs.nodejs
          ]
          ++ linters pkgs;
        };
      });

      apps = forEachSystem (pkgs: {
        generate = {
          type = "app";
          meta.description = "Make ugi.types.schema.json and client/*.json again. Run it in the root of the repository";
          program = lib.getExe (
            pkgs.writeShellApplication {
              name = "generate";
              runtimeInputs = [ (python pkgs) ];
              text = ''
                python tools/make_types.py
                python tools/make_client_tests.py
              '';
            }
          );
        };
      });

      formatter = forEachSystem (
        pkgs:
        pkgs.writeShellApplication {
          name = "format";
          runtimeInputs = linters pkgs;
          text = ''
            ruff format
            biome format --write .
            nixfmt flake.nix
          '';
        }
      );

      checks = forEachSystem (
        pkgs:
        let
          # A copy of the repository in which a command has to succeed.
          check =
            name: tools: command:
            pkgs.runCommand "ugi-${name}" { nativeBuildInputs = tools; } ''
              cp --recursive --no-preserve=mode ${self} source
              cd source
              export HOME=$TMPDIR PYTHONDONTWRITEBYTECODE=1
              ${command}
              touch $out
            '';
        in
        {
          protocol = check "protocol" [ (python pkgs) ] "python tools/check.py";
          client-tests = check "client-tests" [ (python pkgs) ] "python tools/check_client_tests.py";
          copies = check "copies" [ (python pkgs) ] "python tools/test_copy_spec.py";
          generated = check "generated" [ (python pkgs) pkgs.nodejs ] ''
            python tools/make_types.py --check
            python tools/make_client_tests.py --check
            node tools/make_cases.mjs --check
          '';
          format = check "format" (linters pkgs) ''
            ruff format --check
            biome format .
            nixfmt --check flake.nix
          '';
          lint = check "lint" (linters pkgs) ''
            ruff check
            biome lint --error-on-warnings .
            actionlint .github/workflows/*.yml
          '';
        }
      );
    };
}

Feature: The tool and module lists as JSON
  "tool list", "module list" and "tool path" take "--json" and write one JSON document on stdout instead of a table
  or a line: an object with the schema number at the top, never a bare array. Notes and warnings stay on stderr.

  # tool list

  Scenario: The release list and the installed builds, each with how it stands against upstream
    Given the build "v1.7.4" is installed and pinned
    And the build "rolling@2026.11.01.000000" is installed
    And GitHub answers from "releases"
    When I run "tlaup tool list --json"
    Then the exit code is 0
    And stdout is the JSON of the expected file "list_json/tool-list.json"
    And stderr is empty

  Scenario: With GitHub unreachable and nothing cached, the builds are listed and the releases are empty
    Given the build "v1.7.4" is installed and pinned
    And GitHub is unreachable
    When I run "tlaup tool list --json"
    Then the exit code is 0
    And the JSON on stdout has "release_list" equal to "unavailable"
    And the JSON on stdout has "releases" equal to []
    And the JSON on stdout has "builds.0.upstream" equal to null
    And stderr contains "warning:" 1 times

  Scenario: With --installed GitHub is not asked
    Given the build "v1.7.4" is installed and pinned
    And GitHub answers from "releases"
    When I run "tlaup tool list --installed --json"
    Then the exit code is 0
    And the JSON on stdout has "release_list" equal to "not-asked"
    And the JSON on stdout has "builds.0.build" equal to "v1.7.4@5a47802"
    And 0 requests were sent to GitHub

  # tool path

  Scenario: tool path gives the jar and the build it belongs to
    Given the build "v1.7.4" is installed
    And the build "rolling" is installed and pinned
    When I run "tlaup tool path v1.7.4 --json"
    Then the exit code is 0
    And the JSON on stdout has "jar" equal to "{tools}/v1.7.4/tla2tools.jar"
    And the JSON on stdout has "build.build" equal to "v1.7.4@5a47802"
    And stderr is empty

  # module list

  Scenario: The registered modules in name order, with their build time in UTC
    Given the module "Queue" is registered
    And the module "Alpha" is registered
    When I run "tlaup module list --json"
    Then the exit code is 0
    And stdout is the JSON of the expected file "list_json/module-list.json"
    And stderr is empty

  Scenario: With nothing registered, the JSON list is empty and a note on stderr says so
    When I run "tlaup module list --json"
    Then the exit code is 0
    And the JSON on stdout has "modules" equal to []
    And stderr is exactly "no modules are registered"

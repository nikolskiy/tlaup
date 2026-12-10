Feature: The result of a TLC run as JSON
  "tlaup tlc SPEC --json" writes one JSON document on stdout when the run ends, however it ends: tlaup's reading
  of the run, not TLC's messages. Progress, the spec's own output and tlaup's messages go to stderr as plain lines,
  and the live layout is never drawn. The exit code stays TLC's; the document carries it beside the verdict. The
  fake java replays the golden captures.

  # The document

  Scenario Outline: The document of <case> holds the verdict, the counts, the errors and their traces
    Given the build "<build>" is installed and pinned
    And a spec "<spec>" from the golden specs
    And java replays "tlc/<capture>" with exit code <code>
    And java's output has "<tmp>/q01/run" replaced by "{work}"
    When I run "tlaup tlc <spec> --json"
    Then the exit code is <code>
    And stdout is the JSON of the expected file "tlc_json/<case>.json"

    Examples:
      | case                           | build   | capture                                  | spec       | code |
      | success                        | v1.7.4  | v1.7.4/success                           | Success    | 0    |
      | violation                      | v1.7.4  | v1.7.4/violation                         | Violation  | 12   |
      | deadlock                       | v1.7.4  | v1.7.4/deadlock                          | Deadlock   | 11   |
      | liveness-back-to-state         | v1.7.4  | v1.7.4/liveness-back-to-state            | LiveBack   | 13   |
      | rolling-liveness-back-to-state | rolling | 2026.11.15.002146/liveness-back-to-state | LiveBack   | 13   |
      | simulate-violation             | v1.7.4  | v1.7.4/simulate-violation                | Violation  | 12   |
      | dfid-violation                 | v1.7.4  | v1.7.4/dfid-violation                    | Violation  | 0    |
      | deadlock-flag-multierror       | v1.7.4  | v1.7.4/deadlock-flag-multierror          | MultiError | 0    |
      | parse-error                    | v1.7.4  | v1.7.4/parse-error                       | ParseError | 150  |
      | coverage                       | v1.7.4  | v1.7.4/coverage                          | Success    | 0    |
      | checkpoint-recover             | v1.7.4  | v1.7.4/checkpoint-recover                | Slow       | 0    |

  # The streams

  Scenario: Progress and the spec's own output go to stderr, and stdout holds the document alone
    Given the build "v1.7.4" is installed and pinned
    And a spec "Print" from the golden specs
    And java replays "tlc/v1.7.4/print-output" with exit code 11
    When I run "tlaup tlc Print --json"
    Then the exit code is 11
    And the JSON on stdout has "verdict" equal to "errors"
    And stdout does not contain "init-print"
    And stderr contains "init-print"
    And stderr contains "states generated"

  Scenario: On a terminal the layout is not drawn and progress is plain
    Given the build "v1.7.4" is installed and pinned
    And a spec "Violation" from the golden specs
    And java replays "tlc/v1.7.4/violation" with exit code 12
    When I run "tlaup tlc Violation --json" in a terminal 100 by 30
    Then the exit code is 12
    And the terminal stayed on the main screen
    And the terminal contains "44 states generated, 44 distinct"
    And the terminal contains "verdict"

  # A run that does not finish, or does not start

  Scenario: An interrupted run still writes its document, incomplete, with what was found so far
    Given the build "v1.7.4" is installed and pinned
    And a spec "Slow" from the golden specs
    And java replays "tlc/v1.7.4/checkpoint-run" with exit code 0
    And java hangs after line 35
    When I start "tlaup tlc Slow --json" and send SIGINT once java is running
    Then the exit code is 130
    And the JSON on stdout has "verdict" equal to "incomplete"
    And the JSON on stdout has "stopped_by" equal to "SIGINT"
    And the JSON on stdout has "stats" equal to {"total_states": 25, "distinct_states": 25, "queue": 0, "state_depth": 25}

  Scenario: When tlaup fails before TLC starts, the document says the spec was not checked and why
    Given the build "v1.7.4" is installed and pinned
    And a spec "Violation" from the golden specs
    And java is not installed
    When I run "tlaup tlc Violation --json"
    Then the exit code is 3
    And the JSON on stdout has "verdict" equal to "not-checked"
    And the JSON on stdout has "spec" equal to "Violation.tla"
    And the JSON on stdout has "build.build" equal to "v1.7.4@5a47802"
    And the JSON on stdout has "exit_code" equal to null
    And the JSON on stdout has "tlaup_error.exit_code" equal to 3
    And stderr contains "error:" 1 times

  Scenario: A spec that does not exist is named as typed in the not-checked document
    Given the build "v1.7.4" is installed and pinned
    When I run "tlaup tlc Nosuch --json"
    Then the exit code is 4
    And the JSON on stdout has "spec" equal to "Nosuch"
    And the JSON on stdout has "build" equal to null
    And the JSON on stdout has "tlaup_error.exit_code" equal to 4
    And java was not started

  Scenario: A usage error stays a plain message, with nothing on stdout
    Given the build "v1.7.4" is installed and pinned
    And a spec "Violation" from the golden specs
    When I run "tlaup tlc Violation --json --raw"
    Then the exit code is 2
    And stdout is empty
    And stderr contains "error:" 1 times
    And java was not started

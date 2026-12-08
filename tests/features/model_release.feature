Feature: A new Oracle version reaches customers only after shadow and canary
  Scenario: A candidate that asks almost everyone is stopped before any customer sees it
    Given an incumbent that asks a quarter of applicants for each document
    And a candidate that asks almost everyone
    When the candidate is released
    Then it is rejected in shadow
    And no applicant was affected by it

  Scenario: A candidate that decides like the incumbent is promoted
    Given an incumbent that asks a quarter of applicants for each document
    And a candidate that decides exactly like the incumbent
    When the candidate is released
    Then it is promoted

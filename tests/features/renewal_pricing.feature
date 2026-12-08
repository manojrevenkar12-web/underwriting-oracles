Feature: Renewal prices respect the FCA's equivalent new business price rule
  A renewing customer must never pay more than a new customer with the same risk through the same channel
  (ICOBS 6B.2.1R). Vulnerable customers must get fair value (Consumer Duty).

  Scenario: A long-standing customer is quoted no more than a new customer
    Given a renewing customer with 9 years of tenure
    When the renewal Oracle prices the policy
    Then the price is no higher than the equivalent new business price

  Scenario: Tenure does not change the equivalent new business price
    Given a renewing customer with 1 years of tenure
    And the same customer with 9 years of tenure
    When the renewal Oracle prices both
    Then both have the same equivalent new business price

  Scenario: A vulnerable customer is not charged an unfair margin
    Given a renewing customer who is vulnerable
    When the renewal Oracle prices the policy
    Then the price is at most 22% above the estimated claims cost

Feature: Documents are asked for only when they are worth asking for
  Asking an honest applicant for documents costs a sale one time in twenty on comparison sites.
  The Oracle asks only when the loss a document is expected to stop is larger than that cost.

  Scenario: A low-risk applicant buys without uploading anything
    Given an applicant with a long clean history and nothing unusual
    When the document-check Oracle decides
    Then no documents are requested

  Scenario: An applicant with inflated no-claims signs is asked for NCD proof
    Given an applicant who declares the maximum no-claims discount after several re-quotes
    When the document-check Oracle decides
    Then NCD proof is requested
    And every request comes with the expected loss and the cost of asking

  Scenario: A document that contradicts the declaration goes to a person
    Given an NCD proof showing 2 years for an applicant who declared 6
    When the reader checks it
    Then it is flagged as a mismatch with the reason

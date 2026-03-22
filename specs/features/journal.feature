Feature: Daily journal entry
  As a user
  I want to write a journal entry each day and optionally have it summarized
  So that I can reflect on my day and retrieve insights later

  Background:
    Given the FastAPI server is running at http://localhost:8000
    And today's date on the server is 2026-03-22

  Scenario: Create a new journal entry for today
    When I send POST /journal/entries with body:
      """
      {
        "date": "2026-03-22",
        "content": "Had a productive morning. Finished the design doc and pushed the PR."
      }
      """
    Then the response status is 201
    And the response body contains "date": "2026-03-22"
    And the response body contains "content": "Had a productive morning. Finished the design doc and pushed the PR."
    And the response body contains "summary": null
    And the response body contains "status": "draft"
    And the response body contains a non-empty "id" field
    And the response body contains "created_at" as a valid ISO 8601 timestamp
    And the response body contains "updated_at": null

  Scenario: Attempt to create a second entry for the same date
    Given a journal entry exists for date 2026-03-22
    When I send POST /journal/entries with body {"date": "2026-03-22", "content": "Another entry"}
    Then the response status is 409
    And the response body contains "detail": "A journal entry for 2026-03-22 already exists"

  Scenario: Retrieve the journal entry for a specific date
    Given a journal entry exists for date 2026-03-22 with content "Had a productive morning."
    When I send GET /journal/entries/2026-03-22
    Then the response status is 200
    And the response body contains "date": "2026-03-22"
    And the response body contains "content": "Had a productive morning."
    And the response body contains "status": "draft"
    And the response body contains "summary": null

  Scenario: Request a journal entry that does not exist
    When I send GET /journal/entries/2026-01-01
    Then the response status is 404
    And the response body contains "detail": "No journal entry found for 2026-01-01"

  Scenario: Update an existing journal entry's content
    Given a journal entry exists for date 2026-03-22 with content "Had a productive morning."
    And the entry has "status": "draft"
    When I send PATCH /journal/entries/2026-03-22 with body {"content": "Updated reflection after the afternoon."}
    Then the response status is 200
    And the response body contains "content": "Updated reflection after the afternoon."
    And the response body contains "summary": null
    And the response body contains "status": "draft"
    And "updated_at" is a valid ISO 8601 timestamp that is later than "created_at"

  Scenario: Updating a completed entry clears the existing summary
    Given a journal entry exists for date 2026-03-22 with status "complete"
    And the entry has summary "Productive day: design doc finished, PR submitted."
    When I send PATCH /journal/entries/2026-03-22 with body {"content": "Entirely revised reflection."}
    Then the response status is 200
    And the response body contains "content": "Entirely revised reflection."
    And the response body contains "summary": null
    And the response body contains "status": "draft"

  Scenario: Attempt to update a journal entry that does not exist
    When I send PATCH /journal/entries/2026-01-01 with body {"content": "Ghost entry."}
    Then the response status is 404
    And the response body contains "detail": "No journal entry found for 2026-01-01"

  Scenario: Request summarization of a journal entry
    Given a journal entry exists for date 2026-03-22 with status "draft"
    And the entry content is "Had a productive morning. Finished the design doc and pushed the PR."
    When I send POST /journal/entries/2026-03-22/summarize
    Then the response status is 202
    And the response body contains "id" matching the journal entry's id
    And the response body contains "status": "summarizing"
    And an Ollama summarization job is queued for the 2026-03-22 entry

  Scenario: Summarization completes and is attached to the journal entry
    Given a journal entry exists for date 2026-03-22 with status "summarizing"
    When the Ollama job completes with summary "Productive day: design doc finished, PR submitted."
    Then the journal entry for 2026-03-22 has "summary": "Productive day: design doc finished, PR submitted."
    And the journal entry for 2026-03-22 has "status": "complete"

  Scenario: Request summarization for a date with no entry
    When I send POST /journal/entries/2026-01-01/summarize
    Then the response status is 404
    And the response body contains "detail": "No journal entry found for 2026-01-01"

  Scenario: List all journal entries in reverse chronological order
    Given journal entries exist for dates 2026-03-20, 2026-03-21, and 2026-03-22
    When I send GET /journal/entries
    Then the response status is 200
    And the response body contains "total": 3
    And the response body "items" list has 3 entries
    And the first item has "date": "2026-03-22"
    And the last item has "date": "2026-03-20"
    And each item contains the fields: id, date, content_preview, summary, status, created_at

  Scenario: List entries returns content_preview truncated to 200 characters
    Given a journal entry exists for date 2026-03-22 with content that is 500 characters long
    When I send GET /journal/entries
    Then the first item in "items" has "content_preview" with at most 200 characters
    And the full content is available at GET /journal/entries/2026-03-22

  Scenario: List entries when no entries exist returns empty list
    Given the database has no journal entries
    When I send GET /journal/entries
    Then the response status is 200
    And the response body contains "total": 0
    And the response body "items" list is empty

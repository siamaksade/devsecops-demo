Feature: Viewing conversation history
  As a user
  I want to browse and filter my past recorded conversations
  So that I can find and review what was discussed on any given day

  Background:
    Given the FastAPI server is running at http://localhost:8000
    And the database contains the following recordings:
      | id      | label           | started_at               | status       | duration_seconds |
      | rec_001 | Morning standup | 2026-03-20T09:00:00      | complete     | 480              |
      | rec_002 | Design review   | 2026-03-20T14:30:00      | complete     | 3600             |
      | rec_003 | Retrospective   | 2026-03-21T10:00:00      | complete     | 900              |
      | rec_004 | Quick catch-up  | 2026-03-22T08:45:00      | transcribing | null             |

  Scenario: List all recordings in reverse chronological order
    When I send GET /recordings
    Then the response status is 200
    And the response body contains "total": 4
    And the response body "items" list has 4 entries
    And the first item has "id": "rec_004"
    And the last item has "id": "rec_001"
    And each item contains the fields: id, label, status, started_at, duration_seconds

  Scenario: Pagination limits the response
    When I send GET /recordings?limit=2&offset=0
    Then the response status is 200
    And the response body contains "total": 4
    And the response body "items" list has 2 entries
    And the first item has "id": "rec_004"
    And the second item has "id": "rec_003"

  Scenario: Pagination offset skips earlier items
    When I send GET /recordings?limit=2&offset=2
    Then the response status is 200
    And the response body contains "total": 4
    And the response body "items" list has 2 entries
    And the first item has "id": "rec_002"
    And the second item has "id": "rec_001"

  Scenario: Filter recordings by date returns only that day's recordings
    When I send GET /recordings?date=2026-03-20
    Then the response status is 200
    And the response body contains "total": 2
    And the response body "items" list has 2 entries
    And the items are "rec_002" and "rec_001" in that order (reverse chronological)

  Scenario: Filter recordings by date with no matches returns empty list
    When I send GET /recordings?date=2026-01-01
    Then the response status is 200
    And the response body contains "total": 0
    And the response body "items" list is empty

  Scenario: Filter recordings by status
    When I send GET /recordings?status=transcribing
    Then the response status is 200
    And the response body contains "total": 1
    And the response body "items" list has 1 entry
    And the first item has "id": "rec_004"

  Scenario: View a completed recording with full detail
    When I send GET /recordings/rec_001
    Then the response status is 200
    And the response body contains "id": "rec_001"
    And the response body contains "label": "Morning standup"
    And the response body contains "status": "complete"
    And the response body contains "duration_seconds": 480
    And the response body contains "transcript" as a non-empty string
    And the response body contains "summary" as a non-empty string
    And the response body contains "started_at": "2026-03-20T09:00:00"

  Scenario: View a recording that is still processing
    When I send GET /recordings/rec_004
    Then the response status is 200
    And the response body contains "id": "rec_004"
    And the response body contains "status": "transcribing"
    And the response body contains "transcript": null
    And the response body contains "summary": null
    And the response body contains "duration_seconds": null

  Scenario: Request a recording that does not exist
    When I send GET /recordings/rec_999
    Then the response status is 404
    And the response body contains "detail": "Recording rec_999 not found"

  Scenario: Health endpoint reports both backends available
    Given faster-whisper model is loaded and responsive
    And Ollama is running and reachable at its configured endpoint
    When I send GET /health
    Then the response status is 200
    And the response body contains "whisper": "ok"
    And the response body contains "ollama": "ok"

  Scenario: Health endpoint reports Ollama unavailable
    Given faster-whisper model is loaded and responsive
    And Ollama is not running or not reachable
    When I send GET /health
    Then the response status is 200
    And the response body contains "whisper": "ok"
    And the response body contains "ollama": "unavailable"

Feature: Recording a conversation
  As a user
  I want to record, transcribe, and summarize spoken conversations
  So that I have a permanent, searchable record of what was discussed

  Background:
    Given the FastAPI server is running at http://localhost:8000
    And no recording is currently in progress

  Scenario: Start a new recording with a label
    When I send POST /recordings/start with body {"label": "Team standup"}
    Then the response status is 201
    And the response body contains a "recording_id" field
    And the response body contains "status": "recording"
    And the response body contains "label": "Team standup"
    And the response body contains "started_at" as a valid ISO 8601 timestamp

  Scenario: Start a new recording without a label
    When I send POST /recordings/start with an empty body
    Then the response status is 201
    And the response body contains a "recording_id" field
    And the response body contains "status": "recording"
    And the response body contains "label": null

  Scenario: Attempt to start a recording while one is already active
    Given a recording with id "rec_001" is currently in progress with status "recording"
    When I send POST /recordings/start with body {"label": "Another meeting"}
    Then the response status is 409
    And the response body contains "detail": "A recording is already in progress"

  Scenario: Stop a recording and receive a transcribing status
    Given a recording with id "rec_001" is currently in progress with status "recording"
    When I send POST /recordings/stop with recording_id "rec_001" and an audio file attachment
    Then the response status is 202
    And the response body contains "recording_id": "rec_001"
    And the response body contains "status": "transcribing"
    And a background transcription job has been queued for "rec_001"

  Scenario: Attempt to stop a recording that does not exist
    When I send POST /recordings/stop with recording_id "rec_999" and an audio file attachment
    Then the response status is 404
    And the response body contains "detail": "Recording rec_999 not found or not active"

  Scenario: Transcription completes and summarization begins automatically
    Given a recording with id "rec_001" has status "transcribing"
    And the faster-whisper model finishes processing the audio
    Then the recording "rec_001" status transitions to "summarizing"
    And the transcript text is persisted in the database
    And the raw audio file is deleted from disk
    And an Ollama summarization job is queued for "rec_001"

  Scenario: Summarization completes and recording reaches terminal state
    Given a recording with id "rec_001" has status "summarizing"
    And the transcript is "We discussed the Q2 roadmap and assigned owners to each epic."
    When the Ollama job completes with summary "Q2 roadmap reviewed; epic owners assigned."
    Then the recording "rec_001" status transitions to "complete"
    And the summary text is persisted in the database

  Scenario: Retrieve a completed recording with transcript and summary
    Given a recording with id "rec_001" has status "complete"
    And its transcript is "We discussed the Q2 roadmap and assigned owners to each epic."
    And its summary is "Q2 roadmap reviewed; epic owners assigned."
    When I send GET /recordings/rec_001
    Then the response status is 200
    And the response body contains "status": "complete"
    And the response body contains "transcript": "We discussed the Q2 roadmap and assigned owners to each epic."
    And the response body contains "summary": "Q2 roadmap reviewed; epic owners assigned."
    And the response body contains "duration_seconds" as a positive integer

  Scenario: Retrieve a recording that is still transcribing
    Given a recording with id "rec_001" has status "transcribing"
    When I send GET /recordings/rec_001
    Then the response status is 200
    And the response body contains "status": "transcribing"
    And the response body contains "transcript": null
    And the response body contains "summary": null

  Scenario: Transcription fails and recording is marked failed
    Given a recording with id "rec_001" has status "transcribing"
    And the faster-whisper process raises an unrecoverable error
    Then the recording "rec_001" status transitions to "failed"
    And the transcript remains null

  Scenario: Retry a failed recording from the transcription step
    Given a recording with id "rec_001" has status "failed"
    And the transcript for "rec_001" is null
    When I send POST /recordings/rec_001/retry
    Then the response status is 202
    And the response body contains "id": "rec_001"
    And the response body contains "status": "transcribing"
    And a background transcription job is re-queued for "rec_001"

  Scenario: Retry a failed recording from the summarization step
    Given a recording with id "rec_001" has status "failed"
    And the transcript for "rec_001" is "We discussed the Q2 roadmap."
    When I send POST /recordings/rec_001/retry
    Then the response status is 202
    And the response body contains "id": "rec_001"
    And the response body contains "status": "summarizing"
    And a background summarization job is re-queued for "rec_001"

  Scenario: Attempt to retry a recording that is not in failed state
    Given a recording with id "rec_001" has status "complete"
    When I send POST /recordings/rec_001/retry
    Then the response status is 409
    And the response body contains "detail": "Recording rec_001 is not in a failed state"

  Scenario: Manually re-trigger summarization on a completed recording
    Given a recording with id "rec_001" has status "complete"
    And its transcript is "We discussed the Q2 roadmap."
    When I send POST /recordings/rec_001/summarize
    Then the response status is 202
    And the response body contains "id": "rec_001"
    And the response body contains "status": "summarizing"

  Scenario: Attempt to summarize a recording that has no transcript yet
    Given a recording with id "rec_001" has status "transcribing"
    When I send POST /recordings/rec_001/summarize
    Then the response status is 422
    And the response body contains "detail": "Recording rec_001 has no transcript; transcription must complete before summarization"

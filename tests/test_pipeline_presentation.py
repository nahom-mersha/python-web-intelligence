from web_intelligence.pipeline_presentation import collection_message, status_label, status_style


def test_pipeline_status_labels_and_styles():
    assert (status_label(0), status_style(0)) == ("Completed", "success")
    assert (status_label(2), status_style(2)) == ("Partially completed", "warning")
    assert (status_label(1), status_style(1)) == ("Failed", "error")


def test_rate_limit_timestamp_is_converted_to_berlin_timezone():
    errors = (("source-a", "HTTP 429; cooldown until 2026-12-31T01:33:50.799663+00:00"),)
    message = collection_message(2, errors)
    assert "temporarily rate-limited" in message
    assert "02:33 CET on 31 December 2026" in message
    assert "Other pipeline stages may still have completed" in message


def test_rate_limit_timestamp_with_offset_converts_correctly():
    errors = (("source-a", "HTTP 429; cooldown until 2026-12-31T04:00:00+05:00"),)
    assert "00:00 CET on 31 December 2026" in collection_message(2, errors)


def test_rate_limit_without_parseable_time_and_other_errors():
    message = collection_message(1, (("source-a", "HTTP 429; cooldown unavailable"),))
    assert "temporarily rate-limited" in message
    assert "retry after" not in message
    assert collection_message(1, (("source-a", "HTTP request failed: connection reset"),)) is None

"""What counts as said by the customer."""

from langchain_core.messages import HumanMessage

from app.services.receipts import typed_by_customer, words_not_said


def test_words_the_customer_never_said():
    said = [HumanMessage("clear safty goggle pls")]
    assert words_not_said(said, "clear safety goggles") == []
    assert words_not_said(said, "tinted safety goggles") == ["tinted"]


def test_a_code_is_typed_only_as_a_whole():
    said = [HumanMessage("add CBL-PVC-25-TE please")]
    assert typed_by_customer(said, ["CBL-PVC-25-TE"])
    assert not typed_by_customer(said, ["CBL-PVC-25"])

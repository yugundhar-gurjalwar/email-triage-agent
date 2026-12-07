from app.tools import check_stock, lookup_order, run_tool, search_kb


def test_lookup_order_found_and_missing(db):
    assert lookup_order("ORD-1001")["data"]["status"] == "shipped"
    assert "error" in lookup_order("ORD-9999")


def test_check_stock(db):
    assert check_stock("SKU-HX-200")["data"]["quantity"] == 42
    assert check_stock("SKU-GL-310")["data"]["quantity"] == 0
    assert "error" in check_stock("SKU-NOPE-1")


def test_search_kb_ranks_relevant_article_first(db):
    assert search_kb("what is the return policy for damaged goods")["source_id"] == "KB-RET-001"
    assert search_kb("warranty on hydraulic tools")["source_id"] == "KB-WAR-001"


def test_search_kb_returns_error_when_nothing_matches(db):
    assert "error" in search_kb("zzzz qqqq")


def test_run_tool_never_raises(db):
    assert "error" in run_tool("delete_everything", {})
    assert "error" in run_tool("lookup_order", {"wrong_arg": 1})

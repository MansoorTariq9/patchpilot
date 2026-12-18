from app.services import github_client, sandbox, scenarios


def test_parse_github_repo_urls():
    assert github_client.parse_repo_url("MansoorTariq9/patchpilot") == ("MansoorTariq9", "patchpilot")
    assert github_client.parse_repo_url("https://github.com/MansoorTariq9/patchpilot/") == ("MansoorTariq9", "patchpilot")
    assert github_client.parse_repo_url("https://github.com/MansoorTariq9/patchpilot.git") == ("MansoorTariq9", "patchpilot")
    assert github_client._is_relevant_path("app/main.py") is True
    assert github_client._is_relevant_path("node_modules/foo/bar.js") is False
    assert github_client._is_relevant_path("static/logo.png") is False


def test_scenarios_reproduce_real_failures_in_sandbox():
    for s in scenarios.get_scenarios():
        res = sandbox.run_pytest_sandbox(s["filename"], s["code"], s["tests"])
        assert res["passed"] is False, f"Expected baseline failure for {s['id']}"


def test_compute_diff_counts_additions_and_deletions():
    orig = "def add(a, b):\n    return a - b\n"
    fixed = "def add(a, b):\n    return a + b\n"
    diff = sandbox.compute_diff("math_ops.py", orig, fixed)
    assert diff["additions"] == 1
    assert diff["deletions"] == 1
    assert "+    return a + b" in diff["unified_diff"]


def test_passing_code_passes_sandbox():
    code = "def add(a, b):\n    return a + b\n"
    tests = "from math_ops import add\ndef test_add():\n    assert add(2, 3) == 5\n"
    res = sandbox.run_pytest_sandbox("math_ops.py", code, tests)
    assert res["passed"] is True

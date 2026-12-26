from operator_agent.main import registry_counts


def test_registry_counts_only_yaml_entries(tmp_path):
    for name in ("owner", "products", "agents"):
        (tmp_path / "registries" / name).mkdir(parents=True)
    (tmp_path / "registries" / "products" / "example.yaml").write_text("id: example\n")
    (tmp_path / "registries" / "products" / "notes.md").write_text("not an entry\n")

    assert registry_counts(tmp_path) == {"owner": 0, "products": 1, "agents": 0}

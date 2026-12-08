from diligence import build_diligence_entry, redact_sensitive, scan_sensitive


def test_clean_voice_commands_have_zero_findings() -> None:
    samples = [
        "abre o navegador e pesquisa sobre postgres",
        "o que tem no monitor 2?",
        "quanto e 17 vezes 23?",
    ]
    for sample in samples:
        assert scan_sensitive(sample) == []
        cleaned, findings = redact_sensitive(sample)
        assert cleaned == sample
        assert findings == []


def test_detects_and_redacts_api_keys_and_cpf() -> None:
    raw = "Configurar chave sk-ant-api03-secretvalue123456 e CPF 123.456.789-00 no servidor"
    cleaned, findings = redact_sensitive(raw)
    kinds = {f.kind for f in findings}
    assert "OPENAI_OR_ANTHROPIC_KEY" in kinds
    assert "CPF" in kinds
    assert "sk-ant-api03" not in cleaned
    assert "123.456.789-00" not in cleaned
    assert "[REDACTED:OPENAI_OR_ANTHROPIC_KEY]" in cleaned
    assert "[REDACTED:CPF]" in cleaned


def test_detects_github_token_bearer_and_private_key() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
        "token=ghp_1234567890abcdefghij1234 "
        "-----BEGIN OPENSSH PRIVATE KEY-----"
    )
    cleaned, findings = redact_sensitive(raw)
    kinds = {f.kind for f in findings}
    assert {"BEARER_TOKEN", "GITHUB_TOKEN", "PRIVATE_KEY_HEADER"} <= kinds
    assert "ghp_" not in cleaned
    assert "eyJhbGci" not in cleaned


def test_build_diligence_entry_never_leaks_raw_values() -> None:
    findings = scan_sensitive("password=supersecretpass")
    entry = build_diligence_entry(
        mode="augmentation",
        destination="claude",
        findings=findings,
        redacted=True,
    )
    assert entry["delegation_mode"] == "augmentation"
    assert entry["is_local"] is False
    assert entry["findings_count"] == 1
    assert entry["finding_kinds"] == ["PASSWORD_ASSIGNMENT"]
    assert entry["redacted"] is True
    assert "supersecretpass" not in str(entry)

"""ch03 字段级契约与违约报警的验收测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from fde_dirty_data import contract, synthetic


@pytest.mark.fn("M03.F01.I01")
def test_contract_roundtrip_and_fields() -> None:
    built = contract.build_contract()
    assert len(built.fields) == len(synthetic.FIELDS)
    for field in built.fields:
        assert field.type
        assert field.evolution
        assert field.constraints
    path = Path("unused") if False else contract.contract_path()
    assert path.is_file()
    loaded = contract.load_contract(path)
    assert loaded.to_dict() == built.to_dict()


@pytest.mark.fn("M03.F01.I01")
def test_evolution_policy_allows_additive_optional_only() -> None:
    built = contract.build_contract()
    assert contract.check_evolution(built, built) == []
    new_field = contract.FieldContract(
        name="promo_code",
        type="string",
        nullable=True,
        constraints={"pattern": r"^[A-Z0-9]{0,12}$"},
        evolution="additive-optional",
        description="新增可选字段",
    )
    additive = contract.Contract(fields=(*built.fields, new_field))
    assert contract.check_evolution(built, additive) == []
    narrowed = contract.Contract(
        fields=tuple(
            contract.FieldContract(
                name=f.name,
                type="integer" if f.name == "amount" else f.type,
                nullable=f.nullable,
                constraints=f.constraints,
                evolution=f.evolution,
                description=f.description,
            )
            for f in built.fields
        )
    )
    errors = contract.check_evolution(built, narrowed)
    assert any("amount" in e for e in errors)


@pytest.mark.fn("M03.F01.I02")
def test_validate_row_flags_violations_on_clean_and_dirty_rows() -> None:
    built = contract.build_contract()
    clean = synthetic.clean_rows()[0]
    assert contract.validate_row(clean, built) == []
    dirty = dict(clean)
    dirty["amount"] = "-5"
    dirty["email"] = "not-an-email"
    dirty["status"] = "bogus"
    codes = {v.code for v in contract.validate_row(dirty, built)}
    assert {"amount.range", "email.pattern", "status.enum"} <= codes


@pytest.mark.fn("M03.F01.I02")
def test_contract_report_alert_trigger_rate() -> None:
    report = contract.contract_report(synthetic.clean_rows())
    assert report["violations_injected"] >= 40
    assert report["alerts_triggered"] == report["violations_injected"]
    assert report["alert_trigger_rate"] == 1.0
    assert report["false_alarm_rate"] == 0.0

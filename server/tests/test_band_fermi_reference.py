from pathlib import Path

import pytest

from app import create_app


def write_vasprun(path: Path, efermi: float, energies: tuple[float, float] = (6.5, 6.9)):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""<modeling>
  <i name="efermi">{efermi}</i>
  <kpoints><varray name="kpointlist">
    <v>0 0 0</v><v>0.5 0 0</v>
  </varray></kpoints>
  <eigenvalues><array><set><set comment="spin 1">
    <set comment="kpoint 1"><r>{energies[0]} 1</r></set>
    <set comment="kpoint 2"><r>{energies[1]} 0</r></set>
  </set></set></array></eigenvalues>
</modeling>
""",
        encoding="utf-8",
    )


@pytest.fixture()
def band_client(tmp_path: Path, monkeypatch):
    data = tmp_path / "data"
    for name in ("Lattice", "MR", "Band", "fermi_surface", "download"):
        (data / name).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DATA_ROOT", str(data))
    monkeypatch.setenv("LATTICE_DIR", str(data / "Lattice"))
    monkeypatch.setenv("MR_DIR", str(data / "MR"))
    monkeypatch.setenv("DOWNLOAD_DIR", str(data / "download"))
    monkeypatch.setenv("BAND_DIR", str(data / "Band"))
    monkeypatch.setenv("FERMI_ROOT_DIR", str(data / "fermi_surface"))
    app = create_app({"TESTING": True, "AUTH_ENABLED": False})
    return app.test_client(), data


@pytest.mark.parametrize(
    ("variant", "reference_efermi"),
    [("soc", 6.67241863), ("wosoc", 6.72389662)],
)
def test_band_api_uses_self_consistent_fermi_reference(
    band_client, variant: str, reference_efermi: float
):
    client, data = band_client
    mat_id = "Sb_SG166"
    band_variant = "band_soc" if variant == "soc" else "band_wosoc"
    write_vasprun(data / "Band" / mat_id / band_variant / "vasprun.xml", 6.41555344)
    write_vasprun(
        data / "download" / mat_id / variant / "vasprun.xml",
        reference_efermi,
        energies=(6.5, 6.9),
    )

    response = client.get(f"/api/band/{mat_id}?variant={variant}")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["efermi"] == pytest.approx(reference_efermi)
    assert payload["band_efermi"] == pytest.approx(6.41555344)
    assert payload["efermi_source"] == "self_consistent_reference"
    assert payload["bands"][0] == pytest.approx(
        [6.5 - reference_efermi, 6.9 - reference_efermi]
    )


def test_band_api_falls_back_when_self_consistent_reference_is_missing(band_client):
    client, data = band_client
    write_vasprun(
        data / "Band" / "Sb_SG166" / "band_soc" / "vasprun.xml",
        6.41555344,
    )

    response = client.get("/api/band/Sb_SG166?variant=soc")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["efermi"] == pytest.approx(6.41555344)
    assert payload["efermi_source"] == "band_calculation_fallback"
    assert payload["bands"][0] == pytest.approx(
        [6.5 - 6.41555344, 6.9 - 6.41555344]
    )

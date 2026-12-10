"""Páginas leves de fornecedor: lista só cresce, sem CPF, sem ente público, toda raiz da lista vira página ou tem página completa."""
import json, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_fornecedores_leves as fl  # noqa: E402
sys.path.insert(0, str(ROOT / "tests"))
from test_cpf import achar  # noqa: E402  (o mesmo detector do teste de CPF, com o caso "000"+CPF)


def test():
    assert fl.sem_cpf("FULANO DE TAL 123.456.789-01") == "FULANO DE TAL"
    assert fl.sem_cpf("FULANO 12345678901 ME") == "FULANO ME"
    lista = fl.carregar_lista()["raizes"]
    assert lista, "lista vazia"
    # só cresce: tudo o que estava no último commit continua
    try:
        ant = json.loads(subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:dados/fornecedores_lista.json"], capture_output=True, text=True, check=True).stdout)["raizes"]
        sumiu = set(ant) - set(lista)
        assert not sumiu, f"raízes removidas da lista: {sorted(sumiu)[:5]}"
    except subprocess.CalledProcessError:
        pass
    with tempfile.TemporaryDirectory() as t:
        fl.main([t])
        completas = set(json.load(open(ROOT / "dados" / "empresas_index.json", encoding="utf-8")))
        for r in lista:
            assert r in completas or (Path(t) / "empresa" / r / "index.html").exists(), f"sem página: {r}"
        cpf = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
        for f in (Path(t) / "empresa").glob("*/index.html"):
            h = f.read_text(encoding="utf-8")
            assert not cpf.search(h) and not achar(h, "html"), f"CPF em {f.parent.name}"
            assert "fraude" not in h.lower(), f"'fraude' em {f}"
            assert 'rel="canonical"' in h and "leve.css" in h
    print(f"✅ fornecedores leves: {len(lista)} raízes, páginas sem CPF")


if __name__ == "__main__":
    test()

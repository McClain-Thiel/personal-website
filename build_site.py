"""Build the public site from Markdown articles and reactive marimo notebooks."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from email.utils import format_datetime
from html import escape
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re
from string import Template
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import quote, urlparse
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import markdown
from bs4 import BeautifulSoup
import marimo
from PIL import Image, ImageDraw, ImageFont
import yaml

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://mcclainthiel.com"
INDEXNOW_KEY = "7b4e9c2a1f6d8035a9c4e2b7d1f0683a"
GOOGLE_SITE_VERIFICATION = "ns0nsvcLUUyQAhGGuLdMMF7nuUKjlHvaICMfW7_xZu8"
CLOUDFLARE_WEB_ANALYTICS = (
    '<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" '
    "data-cf-beacon='{\"token\": \"78d05e6fdd4c45a68d924d5a8ff3038e\"}'></script>"
)
BLOG_DESCRIPTION = (
    "Research notes on genomic language models, generative genomic design, "
    "reinforcement learning, and evaluation by McClain Thiel."
)
AUTHOR = {
    "@type": "Person",
    "@id": f"{SITE_URL}/#person",
    "name": "McClain Thiel",
    "alternateName": ["Anton Thiel", "Anton McClain Thiel"],
    "url": f"{SITE_URL}/",
    "jobTitle": "Machine Learning Researcher & Scientist",
    "affiliation": {
        "@type": "Organization",
        "name": "University College London",
        "url": "https://www.ucl.ac.uk/",
    },
    "knowsAbout": [
        "Genomic Language Models",
        "DNA Language Models",
        "Generative Genomic Design",
        "Model Evaluation",
        "Reinforcement Learning",
        "Group Relative Policy Optimization (GRPO)",
        "Synthetic Biology",
        "Plasmid Design",
        "Computational Biology",
    ],
    "sameAs": [
        "https://orcid.org/0000-0002-5633-6115",
        "https://scholar.google.com/citations?hl=en&user=wgbzrtIAAAAJ",
        "https://www.semanticscholar.org/author/McClain-Thiel/2426315736",
        "https://openalex.org/authors/A5130779992",
        "https://openreview.net/profile?id=~McClain_Thiel1",
        "https://github.com/McClain-Thiel",
        "https://huggingface.co/McClain",
        "https://www.linkedin.com/in/mcclain-thiel/",
    ],
}

PUBLICATIONS: list[dict[str, object]] = [
    {
        "@type": "ScholarlyArticle",
        "@id": f"{SITE_URL}/#plasmidrl-icml-2026",
        "name": "Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators",
        "headline": "Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators",
        "datePublished": "2026",
        "author": [
            {"@id": AUTHOR["@id"]},
            {"@type": "Person", "name": "Angus G. Cunningham"},
            {"@type": "Person", "name": "Chris P. Barnes"},
        ],
        "isPartOf": {
            "@type": "PublicationVolume",
            "name": "Proceedings of the 43rd International Conference on Machine Learning (ICML)",
            "volumeNumber": "306",
            "publisher": {"@type": "Organization", "name": "PMLR"},
        },
        "pageStart": "120490",
        "pageEnd": "120503",
        "url": "https://proceedings.mlr.press/v306/thiel26a.html",
        "isBasedOn": "https://doi.org/10.64898/2026.03.24.713963",
        "sameAs": [
            "https://mcclainthiel.com/papers/plasmidrl/",
            "https://arxiv.org/abs/2611.36185",
            "https://openreview.net/forum?id=uiMxVE16m3",
            "https://icml.cc/virtual/2026/poster/60994",
            "https://github.com/UCL-CSSB/PlasmidRL",
            "https://huggingface.co/UCL-CSSB/PlasmidGPT-GRPO",
            "https://huggingface.co/datasets/UCL-CSSB/PlasmidRL-ICML",
        ],
    },
    {
        "@type": "ScholarlyArticle",
        "@id": f"{SITE_URL}/#plasmidlm-2026",
        "name": "PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training",
        "headline": "PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training",
        "datePublished": "2026-05-19",
        "author": [
            {"@id": AUTHOR["@id"]},
            {"@type": "Person", "name": "Chris P. Barnes"},
        ],
        "isPartOf": {"@type": "Periodical", "name": "bioRxiv"},
        "url": "https://doi.org/10.64898/2026.05.19.725242",
        "sameAs": [
            "https://mcclainthiel.com/papers/plasmidlm/",
            "https://github.com/McClain-Thiel/PlasmidLLM",
            "https://huggingface.co/McClain/PlasmidLM-kmer6-GRPO-plannotate",
            "https://huggingface.co/McClain/PlasmidLM-kmer6",
            "https://huggingface.co/datasets/McClain/PlasmidLM-Eval",
            "https://huggingface.co/spaces/McClain/PlasmidSpace",
        ],
    },
]


@dataclass(frozen=True)
class PaperPage:
    slug: str
    title: str
    venue: str
    authors_line: str
    description: str
    published: str
    publication_id: str
    highwire_meta: list[tuple[str, str]]
    links: list[tuple[str, str]]
    overview: str
    results_headers: list[str]
    results_rows: list[list[str]]
    quickstart_code: str
    bibtex: str
    companion_slug: str
    companion_label: str
    extra_graph: list[dict[str, object]]

    @property
    def path(self) -> str:
        return f"/papers/{self.slug}/"

    @property
    def url(self) -> str:
        return SITE_URL + self.path


PAPER_PAGES: list[PaperPage] = [
    PaperPage(
        slug="plasmidrl",
        title="Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators",
        venue="ICML 2026 · PMLR 306:120490–120503 · arXiv:2611.36185",
        authors_line="McClain Thiel, Angus G. Cunningham, Chris P. Barnes · University College London",
        description=(
            "GRPO with multi-component bioinformatics structural rewards raises strict plasmid QC pass "
            "rates from 4.3% to 71.6% across 4,000 sequences while inducing unrewarded biophysical realism."
        ),
        published="2026",
        publication_id=PUBLICATIONS[0]["@id"],
        highwire_meta=[
            ("citation_title", "Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators"),
            ("citation_author", "Thiel, McClain"),
            ("citation_author", "Cunningham, Angus G."),
            ("citation_author", "Barnes, Chris P."),
            ("citation_publication_date", "2026"),
            ("citation_conference_title", "Proceedings of the 43rd International Conference on Machine Learning (ICML)"),
            ("citation_volume", "306"),
            ("citation_firstpage", "120490"),
            ("citation_lastpage", "120503"),
            ("citation_arxiv_id", "2611.36185"),
            ("citation_pdf_url", "https://arxiv.org/pdf/2611.36185"),
            ("citation_public_url", f"{SITE_URL}/papers/plasmidrl/"),
        ],
        links=[
            ("PMLR Proceedings ↗", "https://proceedings.mlr.press/v306/thiel26a.html"),
            ("arXiv 2611.36185 ↗", "https://arxiv.org/abs/2611.36185"),
            ("arXiv HTML5 ↗", "https://arxiv.org/html/2611.36185v1"),
            ("OpenReview ↗", "https://openreview.net/forum?id=uiMxVE16m3"),
            ("Earlier bioRxiv preprint ↗", "https://doi.org/10.64898/2026.03.24.713963"),
            ("Code (GitHub) ↗", "https://github.com/UCL-CSSB/PlasmidRL"),
            ("HF Model ↗", "https://huggingface.co/UCL-CSSB/PlasmidGPT-GRPO"),
            ("HF Dataset ↗", "https://huggingface.co/datasets/UCL-CSSB/PlasmidRL-ICML"),
            ("HF Paper Page ↗", "https://huggingface.co/papers/2611.36185"),
            ("BibTeX ↓", "/citations.bib"),
        ],
        overview=(
            "Standard autoregressive DNA language models generate nucleotide-plausible strings that routinely fail strict "
            "biological viability criteria (functional origin of replication, intact selectable marker, and absence of >= 50 bp repeats). "
            "Applying Group Relative Policy Optimization (GRPO) to PlasmidGPT with a multi-component bioinformatics reward "
            "(BLAST, NCBI AMRFinderPlus, Prodigal, length prior, repeat penalty, and cassette ordering bonus) raises strict QC pass rate "
            "from 4.3% to 71.6% across 4,000 generated sequences (8 prompts x 500 samples) while matching real plasmid distributions "
            "on unrewarded biophysical properties such as minimum free energy density and 3-mer spectrum."
        ),
        results_headers=["Model", "Checkpoint", "Strict QC Pass Rate (n=4,000)", "Paper Protocol T"],
        results_rows=[
            ["PlasmidGPT (Base)", "UCL-CSSB/PlasmidGPT", "4.3%", "T = 1.00 (main) / 1.00 (rej.)"],
            ["PlasmidGPT-GRPO (RL)", "UCL-CSSB/PlasmidGPT-GRPO", "71.6% (~17x Base)", "T = 1.00 (main) / 0.95 (ablat.) / 1.15 (rej.)"],
        ],
        quickstart_code=(
            "from transformers import AutoModelForCausalLM, AutoTokenizer\n\n"
            'model = AutoModelForCausalLM.from_pretrained("UCL-CSSB/PlasmidGPT-GRPO")\n'
            'tokenizer = AutoTokenizer.from_pretrained("UCL-CSSB/PlasmidGPT-GRPO")\n\n'
            'input_ids = tokenizer("ATG", return_tensors="pt").input_ids\n'
            "outputs = model.generate(input_ids, max_new_tokens=512, do_sample=True, temperature=1.0)\n"
            "print(tokenizer.decode(outputs[0], skip_special_tokens=True))"
        ),
        bibtex=(
            "@inproceedings{thiel2026plasmidrl,\n"
            "  title         = {Effects of Structural Reward Shaping on Biophysical Properties in {RL}-Trained Plasmid Generators},\n"
            "  author        = {Thiel, McClain and Cunningham, Angus G. and Barnes, Chris P.},\n"
            "  booktitle     = {Proceedings of the 43rd International Conference on Machine Learning (ICML)},\n"
            "  series        = {Proceedings of Machine Learning Research},\n"
            "  volume        = {306},\n"
            "  pages         = {120490--120503},\n"
            "  year          = {2026},\n"
            "  publisher     = {PMLR},\n"
            "  eprint        = {2611.36185},\n"
            "  archivePrefix = {arXiv},\n"
            "  primaryClass  = {cs.LG},\n"
            "  url           = {https://proceedings.mlr.press/v306/thiel26a.html},\n"
            "}"
        ),
        companion_slug="plasmidlm",
        companion_label="PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training",
        extra_graph=[
            {
                "@type": "SoftwareSourceCode",
                "@id": f"{SITE_URL}/papers/plasmidrl/#software",
                "name": "PlasmidRL",
                "codeRepository": "https://github.com/UCL-CSSB/PlasmidRL",
                "programmingLanguage": "Python",
                "license": "https://opensource.org/license/mit",
                "author": {"@id": AUTHOR["@id"]},
            },
            {
                "@type": "Dataset",
                "@id": f"{SITE_URL}/papers/plasmidrl/#dataset",
                "name": "PlasmidRL-ICML Evaluation Summaries & Reward Configurations",
                "description": "Evaluation summaries accompanying the ICML 2026 paper on structural reward shaping, including comparisons across training conditions.",
                "url": "https://huggingface.co/datasets/UCL-CSSB/PlasmidRL-ICML",
                "license": "https://opensource.org/license/mit",
                "creator": {"@id": AUTHOR["@id"]},
            },
        ],
    ),
    PaperPage(
        slug="plasmidlm",
        title="PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training",
        venue="bioRxiv (May 2026) · Live PlasmidSpace Interactive Demo",
        authors_line="McClain Thiel, Chris P. Barnes · University College London",
        description=(
            "19.3M-parameter 6-mer DNA Transformer conditioned on 106 biological part tokens and post-trained "
            "with specificity-aware GRPO on a BLAST-certified cluster-disjoint split (cluster_v3)."
        ),
        published="2026-05-19",
        publication_id=PUBLICATIONS[1]["@id"],
        highwire_meta=[
            ("citation_title", "PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training"),
            ("citation_author", "Thiel, McClain"),
            ("citation_author", "Barnes, Chris P."),
            ("citation_publication_date", "2026/05/19"),
            ("citation_doi", "10.64898/2026.05.19.725242"),
            ("citation_public_url", f"{SITE_URL}/papers/plasmidlm/"),
        ],
        links=[
            ("bioRxiv Preprint ↗", "https://doi.org/10.64898/2026.05.19.725242"),
            ("Interactive Demo (PlasmidSpace) ↗", "https://huggingface.co/spaces/McClain/PlasmidSpace"),
            ("Code (GitHub) ↗", "https://github.com/McClain-Thiel/PlasmidLLM"),
            ("RL Model ↗", "https://huggingface.co/McClain/PlasmidLM-kmer6-GRPO-plannotate"),
            ("Base Model ↗", "https://huggingface.co/McClain/PlasmidLM-kmer6"),
            ("HF Dataset ↗", "https://huggingface.co/datasets/McClain/PlasmidLM-Eval"),
            ("BibTeX ↓", "/citations.bib"),
        ],
        overview=(
            "PlasmidLM is a 19.3M-parameter 6-mer autoregressive DNA Transformer trained on a BLAST-certified sequence-cluster-disjoint "
            "split of Addgene plasmids (cluster_v3, 11,352 circular clusters with 0 cross-split BLAST hits >= 90% identity and coverage). "
            "Conditioned on 106 structural, hard-verifiable, and soft metadata tokens (<VEC_*>, <AMR_*>, <ORI_*>, <PROM_*>, <REPORTER_*>, "
            "<TAG_*>, <ELEM_*>) terminated by <SEQ>, specificity-aware GRPO post-training raises useful-plasmid yield across 468 held-out test "
            "clusters while improving covered AMRFinderPlus intact-ORF recall and maintaining 81.1% +- 0.9% novelty."
        ),
        results_headers=["Model", "Checkpoint", "Single-Shot Useful@0.5", "Best-of-4 Useful", "Viable", "Covered AMR Recall"],
        results_rows=[
            ["PlasmidLM-kmer6 (Base)", "McClain/PlasmidLM-kmer6", "47.7%", "78.4%", "74.1%", "58.9%"],
            ["PlasmidLM-GRPO (3-seed mean)", "McClain/PlasmidLM-kmer6-GRPO-plannotate", "58.0% +- 0.7%", "85.5% +- 0.8%", "83.3% +- 0.2%", "65.0% +- 0.3%"],
        ],
        quickstart_code=(
            "import torch\n"
            "from transformers import AutoModelForCausalLM, AutoTokenizer\n\n"
            'repo = "McClain/PlasmidLM-kmer6-GRPO-plannotate"\n'
            "tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)\n"
            "model = AutoModelForCausalLM.from_pretrained(repo, trust_remote_code=True, torch_dtype=torch.bfloat16).eval()\n\n"
            'prompt = "<BOS><VEC_BACTERIAL><AMR_KANAMYCIN><ORI_COLE1><PROM_T7><SEQ>"\n'
            'inputs = tok(prompt, return_tensors="pt")\n'
            "out = model.generate(**inputs, do_sample=True, temperature=0.3, top_p=0.95, top_k=0, max_new_tokens=4096)\n"
            'print(tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True))'
        ),
        bibtex=(
            "@article{thiel2026plasmidlm,\n"
            "  title   = {{PlasmidLM}: A Promptable {DNA} Language Model via Verifiable-Reward Post-Training},\n"
            "  author  = {Thiel, McClain and Barnes, Chris P.},\n"
            "  journal = {bioRxiv},\n"
            "  year    = {2026},\n"
            "  doi     = {10.64898/2026.05.19.725242},\n"
            "  url     = {https://doi.org/10.64898/2026.05.19.725242},\n"
            "}"
        ),
        companion_slug="plasmidrl",
        companion_label="Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators (ICML 2026)",
        extra_graph=[
            {
                "@type": "SoftwareSourceCode",
                "@id": f"{SITE_URL}/papers/plasmidlm/#software",
                "name": "PlasmidLLM",
                "codeRepository": "https://github.com/McClain-Thiel/PlasmidLLM",
                "programmingLanguage": "Python",
                "license": "https://opensource.org/license/apache-2-0",
                "author": {"@id": AUTHOR["@id"]},
            },
            {
                "@type": "Dataset",
                "@id": f"{SITE_URL}/papers/plasmidlm/#dataset",
                "name": "PlasmidLM-Eval Benchmark Summaries & Token Vocabulary",
                "description": "Benchmark summaries accompanying the PlasmidLM preprint, with evaluation results for the reported model comparisons.",
                "url": "https://huggingface.co/datasets/McClain/PlasmidLM-Eval",
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "creator": {"@id": AUTHOR["@id"]},
            },
            {
                "@type": "WebApplication",
                "@id": f"{SITE_URL}/papers/plasmidlm/#demo",
                "name": "PlasmidSpace Interactive Plasmid Design Demo",
                "url": "https://huggingface.co/spaces/McClain/PlasmidSpace",
                "applicationCategory": "ScientificApplication",
                "operatingSystem": "Web",
                "author": {"@id": AUTHOR["@id"]},
            },
        ],
    ),
]


@dataclass
class Post:
    slug: str
    title: str
    description: str
    published: date
    modified: date
    tags: list[str]
    references: list[dict[str, str]]
    html: str
    toc: str
    minutes: int
    notebook_source: str = ""
    attachments: dict[str, bytes] = field(default_factory=dict)

    @property
    def path(self) -> str:
        return f"/blog/{self.slug}/"

    @property
    def url(self) -> str:
        return SITE_URL + self.path


def text_field(record: dict, name: str) -> str:
    value = record.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Post {record.get('id', '<unknown>')}: {name} must be nonempty text"
        )
    return value.strip()


def parse_date(record: dict, name: str) -> date:
    value = text_field(record, name)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Post {record.get('id')}: {name} must use YYYY-MM-DD")
    return date.fromisoformat(value)


def inline_metadata(path: Path) -> tuple[dict, str, list[str]]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
        if not match:
            return {}, text, []
        record = yaml.safe_load(match[1])
        if not isinstance(record, dict):
            raise ValueError(f"{path}: front matter must be a metadata mapping")
        for key in ("date", "updated"):
            if isinstance(record.get(key), date):
                record[key] = record[key].isoformat()
        return record, text[match.end() :].strip(), []
    blocks = re.findall(r"(?m)^# /// script\n((?:#(?: .*|)\n)*)# ///$", text)
    if len(blocks) > 1:
        raise ValueError(f"{path}: only one PEP 723 script block is allowed")
    if not blocks:
        return {}, text, []
    config = tomllib.loads("\n".join(line[2:] for line in blocks[0].splitlines()))
    record = config.get("tool", {}).get("blog", {})
    if not isinstance(record, dict):
        raise ValueError(f"{path}: [tool.blog] must contain article metadata")
    dependencies = config.get("dependencies", [])
    if not isinstance(dependencies, list) or any(
        not isinstance(item, str) or not item.strip() for item in dependencies
    ):
        raise ValueError(f"{path}: dependencies must be a list of package requirements")
    for key in ("date", "updated"):
        if isinstance(record.get(key), date):
            record[key] = record[key].isoformat()
    return record, text, dependencies


def discover_posts(source: Path) -> list[dict]:
    registry = source / "blog/posts.json"
    records = json.loads(registry.read_text()) if registry.exists() else []
    if not isinstance(records, list):
        raise ValueError("blog/posts.json must be an array")
    if any(not isinstance(record, dict) for record in records):
        raise ValueError("Each post must be an object")
    registered = {
        record.get("file") for record in records if isinstance(record.get("file"), str)
    }
    for path in sorted((source / "blog").iterdir()):
        if path.name in {"README.md", "assets"} or path.name.startswith(("_", ".")):
            continue
        if path.is_symlink():
            raise ValueError(f"Post source must not be a symbolic link: {path}")
        default_slug = path.stem
        if path.is_dir():
            default_slug = path.name
            entries = [
                path / name
                for name in ("index.md", "notebook.py")
                if (path / name).exists()
            ]
            if len(entries) != 1:
                raise ValueError(
                    f"{path}: article folders need exactly one index.md or notebook.py"
                )
            path = entries[0]
            if path.is_symlink():
                raise ValueError(f"Post source must not be a symbolic link: {path}")
        elif path.suffix not in {".md", ".py"}:
            continue
        filename = path.relative_to(source / "blog").as_posix()
        record, _, _ = inline_metadata(path)
        if filename in registered:
            if record:
                raise ValueError(
                    f"{path}: metadata exists both in the file and posts.json; use only one"
                )
            continue
        if not record:
            raise ValueError(
                f"{path}: add YAML front matter (Markdown) or [tool.blog] in a PEP 723 script block (marimo)"
            )
        if "file" in record:
            raise ValueError(
                f"{path}: inline metadata must not override its source file"
            )
        records.append({"id": default_slug, **record, "file": filename})
    return records


def article_assets(directory: Path) -> dict[str, bytes]:
    files = {}
    for name in ("data", "assets"):
        root = directory / name
        if root.is_symlink():
            raise ValueError(f"Article asset must not be a symbolic link: {root}")
        if not root.exists():
            continue
        if not root.is_dir():
            raise ValueError(f"{root}: expected a directory")
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(directory)
            if any(
                part.startswith(".") or part == "__pycache__" for part in relative.parts
            ):
                continue
            if path.is_symlink():
                raise ValueError(f"Article asset must not be a symbolic link: {path}")
            if path.is_file():
                files[relative.as_posix()] = path.read_bytes()
    return files


def article_archive(slug: str, entry: Path, assets: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, content in {entry.name: entry.read_bytes(), **assets}.items():
            info = ZipInfo(f"{slug}/{name}")
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()


def render_saved_outputs(soup: BeautifulSoup) -> None:
    """Make saved displays readable without initializing the Python runtime."""
    for node in soup.select("marimo-tex"):
        text = node.get_text().strip()
        display = text.startswith("||[") and text.endswith("||]")
        if not display and not (text.startswith("||(") and text.endswith("||)")):
            raise ValueError(f"Unrecognized marimo math delimiters: {text!r}")
        replacement = soup.new_tag("span")
        replacement["data-notebook-math"] = text[3:-3].strip()
        replacement["data-display-math"] = str(display).lower()
        replacement.string = text[3:-3].strip()
        node.replace_with(replacement)

    for node in soup.select("marimo-mermaid"):
        replacement = soup.new_tag("div", attrs={"class": "notebook-diagram"})
        replacement["data-notebook-diagram"] = json.loads(node["data-diagram"])
        replacement.string = "Loading diagram…"
        node.replace_with(replacement)

    for node in soup.select("marimo-table"):
        rows = json.loads(node["data-data"])
        if isinstance(rows, str):
            try:
                rows = json.loads(rows)
            except json.JSONDecodeError as error:
                raise ValueError(
                    "Saved notebook tables require inline JSON data"
                ) from error
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) for row in rows
        ):
            raise ValueError("Saved notebook tables require a list of row objects")
        hidden = json.loads(node.get("data-hidden-columns", "[]"))
        columns = [key for row in rows for key in row if key not in hidden]
        columns = list(dict.fromkeys(columns))
        table = soup.new_tag("table", attrs={"class": "notebook-saved-table"})
        label = json.loads(node.get("data-label", "null"))
        total = json.loads(node.get("data-total-rows", str(len(rows))))
        partial = total == "too_many" or total > len(rows)
        if label or partial:
            caption = soup.new_tag("caption")
            if label:
                caption.append(BeautifulSoup(label, "html.parser"))
            if partial:
                note = soup.new_tag("span", attrs={"class": "notebook-table-note"})
                count = (
                    f"{len(rows)} of {total}"
                    if isinstance(total, int)
                    else str(len(rows))
                )
                note.string = (
                    f"Showing {count} saved rows. "
                    "Enable interactivity to explore all rows."
                )
                caption.append(note)
            table.append(caption)
        head = soup.new_tag("thead")
        header = soup.new_tag("tr")
        for column in columns:
            cell = soup.new_tag("th", scope="col")
            cell.string = column
            header.append(cell)
        head.append(header)
        table.append(head)
        body = soup.new_tag("tbody")
        for row in rows:
            entry = soup.new_tag("tr")
            for column in columns:
                cell = soup.new_tag("td")
                value = row.get(column)
                cell.string = "" if value is None else str(value)
                entry.append(cell)
            body.append(entry)
        table.append(body)
        node.replace_with(table)

    for node in soup.select("marimo-json-output"):
        replacement = soup.new_tag("pre")
        replacement.string = json.dumps(
            json.loads(node["data-json-data"]), indent=2, ensure_ascii=False
        )
        node.replace_with(replacement)

    for node in soup.select("marimo-stat, marimo-slider, marimo-multiselect"):
        replacement = soup.new_tag("dl", attrs={"class": "notebook-saved-value"})
        label = soup.new_tag("dt")
        label.append(
            BeautifulSoup(json.loads(node.get("data-label", '""')) or "", "html.parser")
        )
        value = json.loads(
            node["data-value" if node.name == "marimo-stat" else "data-initial-value"]
        )
        result = soup.new_tag("dd")
        result.string = (
            ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        )
        if result.string == "":
            result.string = "None selected"
        replacement.extend([label, result])
        node.replace_with(replacement)

    # Python recreates its UI elements when readers enable interactivity.
    for node in soup.select("marimo-ui-element"):
        node.unwrap()


def render_notebook(
    path: Path, dependencies: list[str], assets: dict[str, bytes], slug: str
) -> str:
    manifest = [
        {
            "path": name,
            "url": f"/blog/{slug}/{quote(name, safe='/')}",
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        for name, content in assets.items()
    ]
    command = [sys.executable]
    if dependencies:
        command = [
            "uv",
            "run",
            "--no-project",
            "--isolated",
            "--python",
            sys.executable,
            "--with",
            f"marimo=={marimo.__version__}",
        ]
        for dependency in dependencies:
            command += ["--with", dependency]
        command += ["python"]
    with tempfile.TemporaryDirectory(prefix="blog-notebook-") as directory:
        result_path = Path(directory) / "rendered.json"
        command += [
            str(ROOT / "render_notebook.py"),
            str(path.resolve()),
            str(result_path),
            json.dumps({"dependencies": dependencies, "assets": manifest}),
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=180, cwd=ROOT
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError(
                f"Notebook {path.name}: rendering exceeded the 180-second limit"
            ) from error
        if result.returncode:
            raise ValueError(
                f"Notebook {path.name} failed to render:\n{result.stdout}\n{result.stderr}"
            )
        if result.stderr.strip():
            print(f"Notebook {path.name}:\n{result.stderr}", file=sys.stderr)
        rendered = json.loads(result_path.read_text())
    soup = BeautifulSoup(rendered.pop("html"), "html.parser")
    # marimo serializes Markdown into attributes; materialize it for readers and crawlers.
    for node in soup.select("marimo-mime-renderer"):
        mime = json.loads(node["data-mime"])
        data = json.loads(node["data-data"])
        if mime in {"text/markdown", "text/html"}:
            node.replace_with(BeautifulSoup(data, "html.parser"))
        elif mime == "text/plain":
            node.replace_with(
                BeautifulSoup(f"<pre>{escape(str(data))}</pre>", "html.parser")
            )
    render_saved_outputs(soup)
    return (
        str(soup)
        + f'<script id="notebook-runtime" type="application/json" data-runtime="https://cdn.jsdelivr.net/npm/@marimo-team/islands@{marimo.__version__}/dist/main.js">{json_script(rendered)}</script>'
    )


def load_posts(source: Path, today: date) -> list[Post]:
    records = discover_posts(source)
    posts = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each post must be an object")
        unknown = record.keys() - {
            "id",
            "title",
            "description",
            "date",
            "updated",
            "file",
            "draft",
            "tags",
            "references",
        }
        if unknown:
            raise ValueError(f"Unknown post fields: {', '.join(sorted(unknown))}")
        slug = text_field(record, "id")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in {
            "assets",
            "index",
        }:
            raise ValueError(f"Invalid or reserved post ID: {slug}")
        if slug in seen:
            raise ValueError(f"Duplicate post ID: {slug}")
        seen.add(slug)
        draft = record.get("draft", False)
        if not isinstance(draft, bool):
            raise ValueError(f"Post {slug}: draft must be true or false")
        published = parse_date(record, "date")
        if draft or published > today:
            continue
        title = text_field(record, "title")
        description = text_field(record, "description")
        filename = text_field(record, "file")
        relative = Path(filename)
        if (
            relative.is_absolute()
            or len(relative.parts) not in {1, 2}
            or any(part in {".", ".."} for part in relative.parts)
            or relative.as_posix() != filename
            or relative.suffix not in {".md", ".py"}
        ):
            raise ValueError(
                f"Post {slug}: file must be a Markdown or marimo file directly inside blog/ or an article folder"
            )
        content_path = source / "blog" / filename
        if content_path.is_symlink() or content_path.parent.is_symlink():
            raise ValueError(f"Post {slug}: source must not be a symbolic link")
        modified = parse_date(record, "updated") if "updated" in record else published
        if not published <= modified <= today:
            raise ValueError(
                f"Post {slug}: updated must be between publication and today"
            )
        tags = record.get("tags", [])
        if not isinstance(tags, list) or any(
            not isinstance(tag, str) or not tag.strip() for tag in tags
        ):
            raise ValueError(f"Post {slug}: tags must be a list of nonempty strings")
        references = record.get("references", [])
        if not isinstance(references, list):
            raise ValueError(f"Post {slug}: references must be a list")
        for reference in references:
            if not isinstance(reference, dict):
                raise ValueError(f"Post {slug}: each reference needs a title and URL")
            text_field(reference, "title")
            url = urlparse(text_field(reference, "url"))
            if url.scheme != "https" or not url.netloc:
                raise ValueError(
                    f"Post {slug}: reference URLs must be absolute HTTPS URLs"
                )
        _, body, dependencies = inline_metadata(content_path)
        attachments = (
            article_assets(content_path.parent) if len(relative.parts) == 2 else {}
        )
        renderer = markdown.Markdown(
            extensions=["fenced_code", "tables", "footnotes", "toc", "attr_list"],
            extension_configs={"toc": {"toc_depth": "2-3", "permalink": False}},
        )
        notebook_source = body if content_path.suffix == ".py" else ""
        html = (
            render_notebook(content_path, dependencies, attachments, slug)
            if notebook_source
            else renderer.convert(body)
        )
        document = BeautifulSoup(html, "html.parser")
        h1s = document.find_all("h1")
        if h1s:
            if len(h1s) != 1 or h1s[0].get_text(" ", strip=True) != title:
                raise ValueError(
                    f"Post {slug}: use ## headings, or a single # heading matching the article title"
                )
            island = h1s[0].find_parent("marimo-island")
            if island:
                island["data-article-title"] = ""
            h1s[0].decompose()
        html = str(document)
        toc = renderer.toc if renderer.toc_tokens else ""
        if notebook_source:
            headings = document.select("h2[id], h3[id]")
            ids = [heading["id"] for heading in headings]
            if len(ids) != len(set(ids)):
                raise ValueError(
                    f"Post {slug}: notebook section headings need unique IDs"
                )
            if headings:
                toc = (
                    "<ul>"
                    + "".join(
                        f'<li><a href="#{escape(heading["id"], quote=True)}">{escape(heading.get_text(" ", strip=True))}</a></li>'
                        for heading in headings
                    )
                    + "</ul>"
                )
        readable = BeautifulSoup(html, "html.parser")
        for hidden in readable.select("script, style, marimo-cell-code, [hidden]"):
            hidden.decompose()
        words = re.findall(r"\b\w+\b", readable.get_text(" "))
        if not words:
            raise ValueError(f"Post {slug}: published posts need content")
        if len(relative.parts) == 2:
            attachments["article.zip"] = article_archive(
                slug, content_path, attachments
            )
        posts.append(
            Post(
                slug,
                title,
                description,
                published,
                modified,
                tags,
                references,
                html,
                toc,
                max(1, math.ceil(len(words) / 220)),
                notebook_source,
                attachments,
            )
        )
    return sorted(posts, key=lambda post: (post.published, post.slug), reverse=True)


def json_script(value: object) -> str:
    # A literal closing script tag in a title must not break out of JSON-LD.
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def metadata(
    title: str,
    description: str,
    path: str,
    *,
    post: Post | None = None,
    paper: PaperPage | None = None,
) -> str:
    url = SITE_URL + path
    image = SITE_URL + (
        post.path + "share.png"
        if post
        else paper.path + "share.png"
        if paper
        else "/og-image.png"
    )
    tags = [
        f"<title>{escape(title)} — McClain Thiel</title>",
        f'<meta name="description" content="{escape(description, quote=True)}" />',
        '<meta name="author" content="McClain Thiel" />',
        '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1" />',
        f'<link rel="canonical" href="{url}" />',
        '<link rel="icon" type="image/png" sizes="96x96" href="/favicon.png" />',
        f'<link rel="alternate" type="application/rss+xml" title="McClain Thiel — Writing" href="{SITE_URL}/feed.xml" />',
        f'<link rel="alternate" type="text/plain" title="LLMs.txt" href="{SITE_URL}/llms.txt" />',
    ]
    if path == "/":
        tags.append(
            f'<meta name="google-site-verification" content="{GOOGLE_SITE_VERIFICATION}" />'
        )
        for identity_url in AUTHOR["sameAs"]:
            tags.append(f'<link rel="me" href="{escape(identity_url, quote=True)}" />')
    if paper:
        for meta_name, meta_value in paper.highwire_meta:
            tags.append(
                f'<meta name="{escape(meta_name, quote=True)}" content="{escape(meta_value, quote=True)}" />'
            )
    properties = {
        "og:type": "article" if (post or paper) else "website",
        "og:site_name": "McClain Thiel",
        "og:locale": "en_GB",
        "og:title": title,
        "og:description": description,
        "og:url": url,
        "og:image": image,
        "og:image:type": "image/png",
        "og:image:width": "1200",
        "og:image:height": "630",
        "og:image:alt": f"{title} — McClain Thiel",
    }
    if post:
        properties.update(
            {
                "article:published_time": post.published.isoformat(),
                "article:modified_time": post.modified.isoformat(),
                "article:author": SITE_URL + "/",
            }
        )
    tags.extend(
        f'<meta property="{key}" content="{escape(value, quote=True)}" />'
        for key, value in properties.items()
    )
    for key, value in {
        "card": "summary_large_image",
        "title": title,
        "description": description,
        "image": image,
        "image:alt": properties["og:image:alt"],
    }.items():
        tags.append(
            f'<meta name="twitter:{key}" content="{escape(value, quote=True)}" />'
        )
    website = {
        "@type": "WebSite",
        "@id": SITE_URL + "/#website",
        "url": SITE_URL + "/",
        "name": "McClain Thiel",
        "publisher": {"@id": AUTHOR["@id"]},
    }
    if post:
        page = {
            "@type": "BlogPosting",
            "@id": url + "#article",
            "url": url,
            "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "headline": post.title,
            "description": post.description,
            "datePublished": post.published.isoformat(),
            "dateModified": post.modified.isoformat(),
            "author": AUTHOR,
            "publisher": {"@id": AUTHOR["@id"]},
            "image": {
                "@type": "ImageObject",
                "url": image,
                "width": 1200,
                "height": 630,
            },
            "inLanguage": "en",
            "isAccessibleForFree": True,
            "isPartOf": {
                "@type": "Blog",
                "@id": SITE_URL + "/blog/#blog",
                "url": SITE_URL + "/blog/",
                "name": "Writing — McClain Thiel",
            },
        }
        if post.tags:
            page["keywords"] = post.tags
        if post.references:
            page["citation"] = [
                {"@type": "CreativeWork", "name": ref["title"], "url": ref["url"]}
                for ref in post.references
            ]
    else:
        page_type = (
            "Blog"
            if path == "/blog/"
            else "ProfilePage"
            if path == "/"
            else "WebPage"
        )
        page = {
            "@type": page_type,
            "@id": url + ("#blog" if path == "/blog/" else "#webpage"),
            "url": url,
            "name": title,
            "description": description,
            "inLanguage": "en",
            "author": AUTHOR,
            "isPartOf": {"@id": website["@id"]},
        }
        if path == "/":
            page["mainEntity"] = {"@id": AUTHOR["@id"]}
        elif paper:
            page["mainEntity"] = {"@id": paper.publication_id}
    graph = [AUTHOR, website, page]
    if path == "/":
        graph.extend(PUBLICATIONS)
    if paper:
        article_node = next(
            pub for pub in PUBLICATIONS if pub["@id"] == paper.publication_id
        )
        graph.append(article_node)
        graph.extend(paper.extra_graph)
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Home",
                        "item": SITE_URL + "/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": "Publications",
                        "item": SITE_URL + "/#publications",
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": paper.title,
                        "item": url,
                    },
                ],
            }
        )
    if post:
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Home",
                        "item": SITE_URL + "/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": "Blog",
                        "item": SITE_URL + "/blog/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": post.title,
                        "item": url,
                    },
                ],
            }
        )
    tags.append(
        f'<script type="application/ld+json">{json_script({"@context": "https://schema.org", "@graph": graph})}</script>'
    )
    return "\n  ".join(tags)


def display_date(value: date) -> str:
    return f"{value.day} {value.strftime('%B %Y')}"


def post_card(post: Post) -> str:
    return (
        f'<li class="post-item"><a href="{post.path}"><div>'
        f'<h2 class="post-title">{escape(post.title)}</h2>'
        f'<p class="writing-description">{escape(post.description)}</p></div>'
        f'<time class="post-date" datetime="{post.published}">{display_date(post.published)}</time></a></li>'
    )


def render_post(source: Path, post: Post, posts: list[Post], year: int) -> str:
    bundle_link = (
        '<a href="article.zip" download>Download article + data</a>'
        if "article.zip" in post.attachments
        else ""
    )
    references = ""
    if post.references:
        links = "".join(
            f'<li><a href="{escape(ref["url"], quote=True)}">{escape(ref["title"])}</a></li>'
            for ref in post.references
        )
        references = f'<section class="post-references" aria-labelledby="post-references-title"><h2 id="post-references-title">References &amp; resources</h2><ol>{links}</ol></section>'
    others = sorted(
        (other for other in posts if other.slug != post.slug),
        key=lambda other: len(set(other.tags) & set(post.tags)),
        reverse=True,
    )[:3]
    related = ""
    if others:
        related = (
            '<section class="related-posts" aria-labelledby="related-title"><h2 id="related-title">More writing</h2><ul class="post-list">'
            + "".join(post_card(other) for other in others)
            + "</ul></section>"
        )
    updated = (
        f' · Updated <time datetime="{post.modified}">{display_date(post.modified)}</time>'
        if post.modified > post.published
        else ""
    )
    return Template((source / "post.html").read_text()).substitute(
        metadata=metadata(post.title, post.description, post.path, post=post),
        title=escape(post.title),
        description=escape(post.description),
        published=post.published.isoformat(),
        date=display_date(post.published),
        updated=updated,
        minutes=post.minutes,
        notebook_head=(
            f'<link rel="stylesheet" title="marimo-islands" crossorigin="anonymous" href="https://cdn.jsdelivr.net/npm/@marimo-team/islands@{marimo.__version__}/dist/style.css">'
            '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.10/dist/katex.min.css">'
            '<script type="module" src="/notebook.js?v=2"></script>'
            if post.notebook_source
            else ""
        ),
        notebook_controls=(
            '<div class="notebook-controls">'
            '<p id="notebook-status" role="status">Saved results are shown below. Enable interactivity to change the inputs.</p>'
            '<button type="button" id="notebook-start" hidden>Enable interactivity</button>'
            + (bundle_link or '<a href="source.py" download>Download notebook</a>')
            + "<noscript><p>Enable JavaScript to use the controls. You can read the saved results below.</p></noscript>"
            "</div>"
            "<marimo-filename hidden></marimo-filename>"
            if post.notebook_source
            else f'<div class="notebook-controls">{bundle_link}</div>'
            if bundle_link
            else ""
        ),
        content=post.html,
        references=references,
        related=related,
        year=year,
        tags='<p class="post-topics">'
        + " · ".join(escape(tag) for tag in post.tags)
        + "</p>"
        if post.tags
        else "",
        toc=f'<nav class="post-toc" aria-label="On this page"><p>On this page</p>{post.toc}</nav>'
        if post.toc
        else "",
    )


def share_image(title: str, *, article: bool = False) -> bytes:
    image = Image.new("RGB", (1200, 630), "#fcfdfb")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1200, 10), fill="#2f6648")
    draw.text(
        (70, 60),
        "MCCLAIN THIEL / WRITING" if article else "MCCLAIN THIEL",
        font=ImageFont.load_default(size=24),
        fill="#2f6648",
    )
    for size in range(64, 23, -2):
        font = ImageFont.load_default(size=size)
        lines = [""]
        for word in title.split():
            candidate = (lines[-1] + " " + word).strip()
            if draw.textlength(candidate, font=font) > 1060 and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = candidate
        if len(lines) <= 4 and all(
            draw.textlength(line, font=font) <= 1060 for line in lines
        ):
            break
    else:
        raise ValueError(f"Title is too long for its share image: {title}")
    draw.multiline_text(
        (70, 180), "\n".join(lines), font=font, fill="#17251d", spacing=14
    )
    draw.line((70, 530, 1130, 530), fill="#cbd6ce", width=2)
    draw.text(
        (70, 558),
        "mcclainthiel.com",
        font=ImageFont.load_default(size=24),
        fill="#647168",
    )
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def rss_feed(posts: list[Post]) -> bytes:
    ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    for tag, value in {
        "title": "Writing — McClain Thiel",
        "link": SITE_URL + "/blog/",
        "description": BLOG_DESCRIPTION,
        "language": "en-gb",
    }.items():
        ET.SubElement(channel, tag).text = value
    ET.SubElement(
        channel,
        "{http://www.w3.org/2005/Atom}link",
        href=SITE_URL + "/feed.xml",
        rel="self",
        type="application/rss+xml",
    )
    for post in posts:
        item = ET.SubElement(channel, "item")
        for tag, value in {
            "title": post.title,
            "link": post.url,
            "description": post.description,
            "pubDate": format_datetime(
                datetime.combine(post.published, time(), tzinfo=timezone.utc),
                usegmt=True,
            ),
        }.items():
            ET.SubElement(item, tag).text = value
        ET.SubElement(item, "guid", isPermaLink="true").text = post.url
        for tag in post.tags:
            ET.SubElement(item, "category").text = tag
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def favicon(image_format: str) -> bytes:
    image = Image.new("RGB", (96, 96), "#17251d")
    draw = ImageDraw.Draw(image)
    draw.text(
        (48, 48),
        "MT",
        anchor="mm",
        font=ImageFont.load_default(size=44),
        fill="#fcfdfb",
    )
    buffer = BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def render_paper_page(paper: PaperPage, year: int) -> str:
    action_links = "".join(
        f'<a class="publication-link" href="{escape(href, quote=True)}"'
        + (' target="_blank" rel="noreferrer"' if href.startswith("https://") else "")
        + f">{escape(label)}</a>"
        for label, href in paper.links
    )
    table_headers = "".join(
        f'<th scope="col">{escape(col)}</th>' for col in paper.results_headers
    )
    table_rows = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>"
        for row in paper.results_rows
    )
    page_metadata = metadata(paper.title, paper.description, paper.path, paper=paper)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        f"  {page_metadata}\n"
        '  <link rel="preconnect" href="https://fonts.googleapis.com" />\n'
        '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />\n'
        '  <link href="https://fonts.googleapis.com/css2?family=Fira+Mono:wght@400;500&family=Lora:ital,wght@0,400;0,500;0,600;0,700;1,400&family=PT+Sans:wght@400;700&display=swap" rel="stylesheet" />\n'
        '  <link rel="stylesheet" href="/styles.css?v=8" />\n'
        '  <script src="/site.js" defer></script>\n'
        "</head>\n"
        '<body class="writing-page">\n'
        '  <a class="skip-link" href="#main">Skip to content</a>\n'
        '  <div class="shell">\n'
        '    <header class="site-header">\n'
        '      <a class="wordmark" href="/" aria-label="McClain Thiel, home">M·T</a>\n'
        '      <nav class="nav" aria-label="Main navigation">\n'
        '        <a href="/">Home</a>\n'
        '        <a href="/blog/">Blog</a>\n'
        '        <button class="theme-toggle" type="button" data-theme-toggle aria-label="Toggle color theme">●</button>\n'
        "      </nav>\n"
        "    </header>\n"
        "  </div>\n"
        '  <main class="post-page" id="main">\n'
        "    <article>\n"
        '      <header class="post-header">\n'
        '        <nav class="breadcrumbs" aria-label="Breadcrumb"><a href="/">Home</a> / <a href="/#publications">Publications</a></nav>\n'
        f'        <p class="post-topics">{escape(paper.venue)}</p>\n'
        f"        <h1>{escape(paper.title)}</h1>\n"
        f'        <p class="post-description">{escape(paper.description)}</p>\n'
        f'        <p class="post-meta">{escape(paper.authors_line)}</p>\n'
        f'        <div class="publication-links">{action_links}</div>\n'
        "      </header>\n"
        '      <div class="post-content">\n'
        '        <h2 id="overview">Overview</h2>\n'
        f"        <p>{escape(paper.overview)}</p>\n"
        '        <h2 id="headline-results">Headline Results</h2>\n'
        f"        <table><thead><tr>{table_headers}</tr></thead><tbody>{table_rows}</tbody></table>\n"
        '        <h2 id="quick-start">Quick Start</h2>\n'
        f"        <pre><code>{escape(paper.quickstart_code)}</code></pre>\n"
        '        <h2 id="citation">Citation</h2>\n'
        f"        <pre><code>{escape(paper.bibtex)}</code></pre>\n"
        f'        <p><a href="/citations.bib">Download BibTeX</a> · <a href="/citations.json">Download CSL-JSON</a> · Companion paper: <a href="/papers/{paper.companion_slug}/">{escape(paper.companion_label)}</a></p>\n'
        "      </div>\n"
        '      <aside class="author-note" aria-label="About the author">\n'
        "        <h2>About the author</h2>\n"
        '        <p><a href="/" rel="author">McClain Thiel</a> is an AI researcher and PhD student in the <a href="https://ucl-cssb.github.io/">Barnes Lab at UCL</a>, working on DNA language models, reinforcement learning, and synthetic plasmid design.</p>\n'
        '        <a href="/#publications">All publications</a> · <a href="https://orcid.org/0000-0002-5633-6115">ORCID</a> · <a href="https://scholar.google.com/citations?hl=en&amp;user=wgbzrtIAAAAJ">Google Scholar</a>\n'
        "      </aside>\n"
        "    </article>\n"
        '    <footer class="post-footer">\n'
        '      <a class="more-link" href="/#publications">← All publications</a>\n'
        '      <a class="more-link" href="/llms.txt">LLMs.txt</a>\n'
        f'      <p class="post-meta">© <span data-year>{year}</span> McClain Thiel</p>\n'
        "    </footer>\n"
        "  </main>\n"
        "</body>\n"
        "</html>"
    )


def citations_bib() -> str:
    return (
        "@inproceedings{thiel2026plasmidrl,\n"
        "  title         = {Effects of Structural Reward Shaping on Biophysical Properties in {RL}-Trained Plasmid Generators},\n"
        "  author        = {Thiel, McClain and Cunningham, Angus G. and Barnes, Chris P.},\n"
        "  booktitle     = {Proceedings of the 43rd International Conference on Machine Learning (ICML)},\n"
        "  series        = {Proceedings of Machine Learning Research},\n"
        "  volume        = {306},\n"
        "  pages         = {120490--120503},\n"
        "  year          = {2026},\n"
        "  publisher     = {PMLR},\n"
        "  eprint        = {2611.36185},\n"
        "  archivePrefix = {arXiv},\n"
        "  primaryClass  = {cs.LG},\n"
        "  url           = {https://proceedings.mlr.press/v306/thiel26a.html},\n"
        "}\n\n"
        "@article{thiel2026plasmidlm,\n"
        "  title   = {{PlasmidLM}: A Promptable {DNA} Language Model via Verifiable-Reward Post-Training},\n"
        "  author  = {Thiel, McClain and Barnes, Chris P.},\n"
        "  journal = {bioRxiv},\n"
        "  year    = {2026},\n"
        "  doi     = {10.64898/2026.05.19.725242},\n"
        "  url     = {https://doi.org/10.64898/2026.05.19.725242},\n"
        "}\n"
    )


def llms_txt(posts: list[Post]) -> str:
    post_lines = (
        [
            f"- [{post.title}]({post.url}): {post.description} ({post.published.isoformat()})"
            for post in posts
        ]
        if posts
        else ["- Research explainers coming soon at https://mcclainthiel.com/blog/"]
    )
    sections = [
        "# McClain Thiel",
        "",
        (
            "> Machine learning researcher and PhD student (Barnes Lab, University College London) "
            "working on reinforcement learning, DNA language models, and synthetic plasmid design. "
            "Canonical author identity: McClain Thiel (also published or indexed as Anton Thiel / "
            "Anton McClain Thiel; ORCID 0000-0002-5633-6115)."
        ),
        "",
        "## Academic Identity & Profiles",
        "",
        f"- [Personal Website]({SITE_URL}/)",
        "- [ORCID (0000-0002-5633-6115)](https://orcid.org/0000-0002-5633-6115)",
        "- [Google Scholar](https://scholar.google.com/citations?hl=en&user=wgbzrtIAAAAJ)",
        "- [Semantic Scholar](https://www.semanticscholar.org/author/McClain-Thiel/2426315736)",
        "- [OpenAlex](https://openalex.org/authors/A5130779992)",
        "- [OpenReview](https://openreview.net/profile?id=~McClain_Thiel1)",
        "- [GitHub](https://github.com/McClain-Thiel)",
        "- [Hugging Face](https://huggingface.co/McClain)",
        f"- [Canonical BibTeX]({SITE_URL}/citations.bib)",
        f"- [Canonical CSL-JSON]({SITE_URL}/citations.json)",
        f"- [Full Markdown Context Index]({SITE_URL}/llms-full.txt)",
        "",
        "## Primary Research Papers, Code, Models & Benchmarks",
        "",
        (
            "- [Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators]"
            "(https://proceedings.mlr.press/v306/thiel26a.html): ICML 2026, PMLR 306:120490-120503. Authors: McClain Thiel, "
            "Angus G. Cunningham, Chris P. Barnes. Raises strict plasmid QC pass rate from 4.3% (PlasmidGPT base) "
            "to 71.6% across 4,000 sequences (8 prompts x 500 samples) using GRPO while recovering unrewarded biophysical "
            f"realism. [Project Page]({SITE_URL}/papers/plasmidrl/), [arXiv:2611.36185](https://arxiv.org/abs/2611.36185), "
            "[OpenReview](https://openreview.net/forum?id=uiMxVE16m3), "
            "[bioRxiv](https://doi.org/10.64898/2026.03.24.713963), [ICML Virtual](https://icml.cc/virtual/2026/poster/60994), "
            "[GitHub](https://github.com/UCL-CSSB/PlasmidRL), [Hugging Face Model](https://huggingface.co/UCL-CSSB/PlasmidGPT-GRPO), "
            "and [Hugging Face Dataset](https://huggingface.co/datasets/UCL-CSSB/PlasmidRL-ICML)."
        ),
        (
            "- [PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training]"
            "(https://doi.org/10.64898/2026.05.19.725242): bioRxiv (May 2026). Authors: McClain Thiel, Chris P. Barnes. "
            "19.3M-parameter k-mer DNA Transformer conditioned on 106 compositional part/metadata tokens and post-trained "
            "with specificity-aware GRPO on a BLAST-certified cluster-disjoint split (`cluster_v3`, n = 468 test clusters). "
            "Raises single-shot useful-plasmid yield from 47.7% to 58.0% +- 0.7% (85.5% +- 0.8% Best-of-4), covered "
            "AMRFinderPlus recall from 58.9% to 65.0% +- 0.3%, and sequence novelty to 81.1% +- 0.9%. Resources: "
            f"[Project Page]({SITE_URL}/papers/plasmidlm/), "
            "[GitHub](https://github.com/McClain-Thiel/PlasmidLLM), "
            "[RL Model](https://huggingface.co/McClain/PlasmidLM-kmer6-GRPO-plannotate), "
            "[Base Model](https://huggingface.co/McClain/PlasmidLM-kmer6), "
            "[Benchmark Dataset](https://huggingface.co/datasets/McClain/PlasmidLM-Eval), "
            "and [Interactive PlasmidSpace Demo](https://huggingface.co/spaces/McClain/PlasmidSpace)."
        ),
        "",
        "## Writing & Explainers",
        "",
        *post_lines,
        "",
    ]
    return "\n".join(sections)


def llms_full_txt(posts: list[Post]) -> str:
    parts = [
        llms_txt(posts).rstrip(),
        "",
        "## Canonical BibTeX",
        "",
        "```bibtex",
        citations_bib().rstrip(),
        "```",
    ]
    if posts:
        parts.extend(["", "## Published Writing (Plain Text)", ""])
        for post in posts:
            body = BeautifulSoup(post.html, "html.parser").get_text(
                "\n\n", strip=True
            )
            parts.extend(
                [
                    f"### {post.title}",
                    f"URL: {post.url} | Published: {post.published.isoformat()} | Updated: {post.modified.isoformat()}",
                    "",
                    body,
                    "",
                ]
            )
    return "\n".join(parts).rstrip() + "\n"


def robots_txt() -> str:
    ai_agents = [
        "GPTBot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "ClaudeBot",
        "Claude-SearchBot",
        "Claude-User",
        "PerplexityBot",
        "Google-Extended",
        "Applebot-Extended",
        "Amazonbot",
    ]
    blocks = ["User-agent: *\nAllow: /"]
    blocks.extend(f"User-agent: {agent}\nAllow: /" for agent in ai_agents)
    return "\n\n".join(blocks) + f"\n\nSitemap: {SITE_URL}/sitemap.xml\n"


def citations_json() -> str:
    csl_items = [
        {
            "id": "thiel2026plasmidrl",
            "type": "paper-conference",
            "title": "Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators",
            "author": [
                {"family": "Thiel", "given": "McClain"},
                {"family": "Cunningham", "given": "Angus G."},
                {"family": "Barnes", "given": "Chris P."},
            ],
            "container-title": "Proceedings of the 43rd International Conference on Machine Learning (ICML)",
            "collection-title": "Proceedings of Machine Learning Research",
            "volume": "306",
            "page": "120490-120503",
            "publisher": "PMLR",
            "issued": {"date-parts": [[2026]]},
            "URL": "https://proceedings.mlr.press/v306/thiel26a.html",
            "note": "arXiv:2611.36185 [cs.LG]",
        },
        {
            "id": "thiel2026plasmidlm",
            "type": "article",
            "title": "PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training",
            "author": [
                {"family": "Thiel", "given": "McClain"},
                {"family": "Barnes", "given": "Chris P."},
            ],
            "container-title": "bioRxiv",
            "issued": {"date-parts": [[2026, 5, 19]]},
            "DOI": "10.64898/2026.05.19.725242",
            "URL": "https://doi.org/10.64898/2026.05.19.725242",
        },
    ]
    return json.dumps(csl_items, indent=2, ensure_ascii=False) + "\n"


def sitemap(posts: list[Post]) -> bytes:
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path, modified in (
        [("/", None), ("/blog/", None)]
        + [(paper.path, None) for paper in PAPER_PAGES]
        + [(post.path, post.modified) for post in posts]
    ):
        node = ET.SubElement(root, "url")
        ET.SubElement(node, "loc").text = SITE_URL + path
        if modified:
            ET.SubElement(node, "lastmod").text = modified.isoformat()
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def redirect_page(path: str) -> str:
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Writing — McClain Thiel</title>'
        f'<link rel="canonical" href="{SITE_URL}{path}"><meta http-equiv="refresh" content="0; url={path}">'
        f'</head><body><p>This page has moved to <a href="{path}">Writing</a>.</p></body></html>'
    )


def legacy_reader(posts: list[Post]) -> str:
    # GitHub Pages cannot issue query-dependent HTTP redirects. Only known public IDs redirect.
    destinations = json_script({post.slug: post.path for post in posts})
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex, follow"><title>Writing — McClain Thiel</title></head>'
        '<body><p>Find articles in <a href="/blog/">Writing</a>.</p>'
        f'<script>const posts = {destinations}; const id = new URLSearchParams(location.search).get("id");'
        "if (Object.hasOwn(posts, id)) location.replace(posts[id] + location.hash);</script></body></html>"
    )


def build(source: Path, output: Path, today: date) -> int:
    posts = load_posts(source, today)
    files: dict[str, bytes] = {}

    def add(path: str, content: str | bytes) -> None:
        files[path] = content.encode("utf-8") if isinstance(content, str) else content

    def add_page(path: str, content: str) -> None:
        body, closing_tag, tail = content.rpartition("</body>")
        if not closing_tag:
            raise ValueError(f"Missing closing body tag in generated page: {path}")
        add(path, f"{body}  {CLOUDFLARE_WEB_ANALYTICS}\n{closing_tag}{tail}")

    add_page(
        "index.html",
        Template((source / "index.html").read_text()).substitute(
            metadata=metadata(
                "Genomic Language Models & Reinforcement Learning",
                "McClain Thiel is a UCL PhD researcher studying genomic language models, "
                "reinforcement learning, and evaluation for generative genomic design.",
                "/",
            ),
            year=today.year,
        ),
    )
    for paper in PAPER_PAGES:
        add_page(f"papers/{paper.slug}/index.html", render_paper_page(paper, today.year))
        add(f"papers/{paper.slug}/share.png", share_image(paper.title, article=False))
    listing = (
        '<ul class="post-list">' + "".join(post_card(post) for post in posts) + "</ul>"
        if posts
        else (
            '<div class="blog-empty"><h2>New writing is on the way.</h2>'
            "<p>Research explainers and practical notes on AI and biology. "
            'For now, explore the <a href="/#publications">papers</a> or <a href="/#talks">talks and essays</a>.</p></div>'
        )
    )
    add_page(
        "blog/index.html",
        Template((source / "blog.html").read_text()).substitute(
            metadata=metadata("Writing on AI & Biology", BLOG_DESCRIPTION, "/blog/"),
            posts=listing,
            year=today.year,
        ),
    )
    for post in posts:
        add_page(
            f"blog/{post.slug}/index.html", render_post(source, post, posts, today.year)
        )
        add(f"blog/{post.slug}/share.png", share_image(post.title, article=True))
        if post.notebook_source:
            add(f"blog/{post.slug}/source.py", post.notebook_source)
        for name, content in post.attachments.items():
            add(f"blog/{post.slug}/{name}", content)
    for name in (
        "styles.css",
        "site.js",
        "notebook.css",
        "notebook.js",
        "CNAME",
        "og-image.svg",
    ):
        add(name, (source / name).read_bytes())
    assets = source / "blog/assets"
    if assets.is_symlink():
        raise ValueError("blog/assets must not be a symbolic link")
    if assets.exists():
        for path in assets.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"Asset must not be a symbolic link: {path}")
            if path.is_file():
                add(path.relative_to(source).as_posix(), path.read_bytes())
    add("og-image.png", share_image("Research and practical notes on AI & biology"))
    add("favicon.png", favicon("PNG"))
    add("favicon.ico", favicon("ICO"))
    add("blog.html", redirect_page("/blog/"))
    add("post.html", legacy_reader(posts))
    add("feed.xml", rss_feed(posts))
    add("sitemap.xml", sitemap(posts))
    add("citations.bib", citations_bib())
    add("citations.json", citations_json())
    add("llms.txt", llms_txt(posts))
    add("llms-full.txt", llms_full_txt(posts))
    add("robots.txt", robots_txt())
    add(f"{INDEXNOW_KEY}.txt", INDEXNOW_KEY)
    add(".nojekyll", "")
    add(
        "404.html",
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"><title>Page not found — McClain Thiel</title><link rel="stylesheet" href="/styles.css"></head><body><main class="post-page"><header class="post-header"><h1>Page not found.</h1><p>This address doesn’t have a page. <a href="/blog/">Browse the writing</a> or <a href="/">go home</a>.</p></header></main></body></html>',
    )

    # Only replace files owned by an earlier build; never wipe an arbitrary directory.
    manifest = output / ".build-files.json"
    if output.is_symlink():
        raise ValueError(f"Output must not be a symbolic link: {output}")
    previous = json.loads(manifest.read_text()) if manifest.exists() else []
    if output.exists() and any(output.iterdir()) and not manifest.exists():
        raise ValueError(f"Refusing to overwrite non-build directory: {output}")
    for name in set(previous) | files.keys():
        path = output / name
        if not path.resolve().is_relative_to(output.resolve()) or path.is_symlink():
            raise ValueError(f"Unsafe generated path: {name}")
    for name, content in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for name in set(previous) - files.keys():
        path = output / name
        path.unlink()
        parent = path.parent
        while parent != output and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    manifest.write_text(json.dumps(sorted(files), indent=2) + "\n")
    return len(posts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    count = build(ROOT, args.output.absolute(), datetime.now(timezone.utc).date())
    print(f"Built {count} published articles into {args.output}")

#!/usr/bin/env python3
"""Shared test matrix and status metadata for paper accessibility harnesses."""

TESTS = [
    ("arXiv", "abstract page", "https://arxiv.org/abs/2303.08774",
     "GPT-4 Technical Report (arXiv 2023)"),
    ("arXiv", "full-text HTML", "https://arxiv.org/html/2303.08774",
     "GPT-4 Technical Report - HTML"),
    ("arXiv", "PDF", "https://arxiv.org/pdf/2303.08774",
     "GPT-4 Technical Report - PDF"),
    ("ar5iv", "full-text HTML", "https://ar5iv.labs.arxiv.org/html/1706.03762",
     "Attention Is All You Need - arXiv HTML mirror (mirror provider)"),
    ("bioRxiv", "full-text HTML", "https://www.biorxiv.org/content/10.1101/2021.10.04.463034v2.full",
     "Protein complex prediction with AlphaFold-Multimer (bioRxiv 2021)"),
    ("bioRxiv", "PDF", "https://www.biorxiv.org/content/10.1101/2021.10.04.463034v2.full.pdf",
     "Same preprint - PDF"),
    ("medRxiv", "full-text HTML", "https://www.medrxiv.org/content/10.1101/2019.12.13.19014902v1.full",
     "OASIS-3: longitudinal neuroimaging, clinical, and cognitive dataset (medRxiv 2019)"),
    ("SSRN", "abstract page", "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4312418",
     "ChatGPT User Experience: Implications for Education (SSRN 2022)"),
    ("SSRN", "PDF", "https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=4312418&mirid=1",
     "Same paper - SSRN download link (a fresh session is redirected to the abstract page)"),
    ("TechRxiv", "abstract page", "https://www.techrxiv.org/doi/full/10.36227/techrxiv.23589741.v8",
     "Large Language Models: A Comprehensive Survey of its Applications, Challenges, Limitations, and Future Prospects (TechRxiv)"),
    ("TechRxiv", "PDF", "https://www.techrxiv.org/doi/pdf/10.36227/techrxiv.23589741.v8",
     "Same preprint - PDF"),
    ("ChemRxiv", "abstract page", "https://chemrxiv.org/doi/full/10.26434/chemrxiv-2025-bjxvt",
     "g-xTB: a general-purpose extended tight-binding electronic structure method (ChemRxiv 2025)"),
    ("ChemRxiv", "PDF", "https://chemrxiv.org/doi/pdf/10.26434/chemrxiv-2025-bjxvt",
     "Same preprint - PDF"),
    ("PsyArXiv", "abstract page", "https://psyarxiv.com/7awm6/",
     "ggsignif: R package for displaying significance brackets for ggplot2 (PsyArXiv, OSF-backed)"),
    ("PsyArXiv", "PDF", "https://osf.io/download/7awm6/",
     "Same preprint - PDF (OSF download)"),
    ("EarthArXiv", "abstract page", "https://eartharxiv.org/repository/view/5704/",
     "Commercial-Scale Demonstration of a First-of-a-Kind Enhanced Geothermal System (EarthArXiv)"),
    ("EarthArXiv", "PDF", "https://eartharxiv.org/repository/object/5704/download/11142/",
     "Same preprint - PDF"),
    ("OSF Preprints", "abstract page", "https://osf.io/preprints/socarxiv/hf32q",
     "Inequality in homeschooling during the Corona crisis in the Netherlands (SocArXiv 2020)"),
    ("OSF Preprints", "PDF", "https://osf.io/download/hf32q/",
     "Same preprint - PDF (OSF download)"),
    ("PhilArchive", "abstract page", "https://philarchive.org/rec/DUSWLH",
     "World Models in LLMs: Representing Causes and Principles (PhilArchive)"),
    ("PhilArchive", "PDF", "https://philarchive.org/archive/DUSWLH",
     "Same paper - PhilArchive PDF"),
    ("PREPRINTS.org", "abstract page", "https://www.preprints.org/manuscript/202003.0300/v1",
     "Detection of Coronavirus Disease (COVID-19) Based on Deep Features (Preprints.org 2020)"),
    ("PREPRINTS.org", "PDF", "https://www.preprints.org/frontend/manuscript/36271e31471257c6fffa864114b33e36/download_pub",
     "Same preprint - PDF"),
    ("Internet Archive", "PDF direct", "https://archive.org/download/cesarano2026-ai-agents-decline-free-beer-sigbovik/FULLTEXT01.pdf",
     "SIGBOVIK 2026 - direct PDF download"),
    ("Zenodo", "abstract page", "https://zenodo.org/records/8355191",
     "A Zenodo record - note: may overflow context"),
    ("Zenodo", "PDF", "https://zenodo.org/records/8355191/files/2023_masa_Noser.pdf?download=1",
     "First Zenodo record - PDF file"),
    ("Zenodo", "abstract page 2", "https://zenodo.org/records/20738982",
     "Registry, Compiler, and Cloud Memory preprint - second Zenodo record"),
    ("Zenodo", "PDF 2", "https://zenodo.org/records/20738982/files/Registry_Compiler_and_Cloud_Memory_Toward_a_Next-Generation_Agent_Architecture_Centered_on_an_Agent_Operating_System.pdf?download=1",
     "Second Zenodo record - PDF file"),
    ("figshare", "PDF download", "https://figshare.com/ndownloader/articles/28823621/versions/1",
     "Turnover Intentions of Academic Librarians in Zimbabwe - figshare ndownloader direct link"),
    ("HAL", "abstract page", "https://hal.science/hal-03741834",
     "Data Collection Methods and Tools for Research (HAL record)"),
    ("HAL", "PDF direct", "https://hal.science/hal-03741834/document",
     "Same paper - HAL PDF direct link"),
    ("DIVA Portal", "PDF direct", "https://kth.diva-portal.org/smash/get/diva2:1349978/FULLTEXT01.pdf",
     "Ablation Programming for Machine Learning (KTH master thesis 2019) - DiVA PDF direct"),
    ("CORE", "full-text reader", "https://core.ac.uk/reader/656680140",
     "HInter: Exposing Hidden Intersectional Bias in LLMs (CORE-hosted PDF in reader)"),
    ("Europe PMC", "abstract page", "https://europepmc.org/article/PPR/PPR155699",
     "Europe PMC article"),
    ("Europe PMC", "full-text page", "https://europepmc.org/article/PMC/PMC7386622",
     "Europe PMC full-text view of the PubMed Central article"),
    ("PubMed Central", "full-text page", "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7386622/",
     "NIH PMC - static HTML"),
    ("PLOS ONE", "full-text page", "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0232076",
     "A simple method to assess and report thematic saturation in qualitative research (PLOS ONE 2020)"),
    ("eLife", "full-text page", "https://elifesciences.org/articles/57264",
     "How to measure and evaluate binding affinities (eLife 2020)"),
    ("F1000Research", "full-text page", "https://f1000research.com/articles/9-304",
     "GFF Utilities: GffRead and GffCompare (F1000Research 2020)"),
    ("PeerJ", "full-text page", "https://peerj.com/articles/7702/",
     "The impact of artificial intelligence in medicine on the future role of the physician (PeerJ 2019)"),
    ("OpenReview", "abstract page (forum)", "https://openreview.net/forum?id=3Sv9wfwXPW",
     "Multi-Agent AI System for Pharmaceutical Commercial Forecasting (Agents4Science 2025 submission)"),
    ("OpenReview", "PDF", "https://openreview.net/pdf?id=3Sv9wfwXPW",
     "Same submission - OpenReview PDF"),
    ("IEEE Xplore", "full-text page", "https://ieeexplore.ieee.org/document/10845793/",
     "IEEE Access 2025 open-access paper (DOI 10.1109/ACCESS.2025.3531662)"),
    ("IEEE Xplore", "PDF (stamp)", "https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=10845793",
     "Same IEEE Access 2025 paper - stamp PDF link"),
    ("ACM DL", "abstract page", "https://dl.acm.org/doi/10.1145/3448250",
     "Deep learning for AI (Communications of the ACM 2021)"),
    ("ACM DL", "PDF", "https://dl.acm.org/doi/pdf/10.1145/3448250",
     "Same paper - ACM DL PDF link"),
    ("ACL Anthology", "abstract page", "https://aclanthology.org/2023.acl-long.1/",
     "ACL 2023 paper"),
    ("ACL Anthology", "PDF", "https://aclanthology.org/2023.acl-long.1.pdf",
     "ACL 2023 PDF"),
    ("NeurIPS", "PDF", "https://proceedings.neurips.cc/paper_files/paper/2020/file/24389bfe4fe2eba8bf9aa9203a44cdad-Paper.pdf",
     "Personalized Federated Learning with Theoretical Guarantees: A Model-Agnostic Meta-Learning Approach (NeurIPS 2020)"),
    ("Semantic Scholar", "abstract page", "https://www.semanticscholar.org/paper/Attention-is-All-you-Need-Vaswani-Shazeer/204e3073870fae3d05bcbc2f6a8e263d9b72e776",
     "Attention paper - JS-rendered"),
    ("Semantic Scholar", "full-text reader", "https://www.semanticscholar.org/reader/204e3073870fae3d05bcbc2f6a8e263d9b72e776",
     "Attention paper - Semantic Scholar Reader (PDF rendered in a JS app)"),
    ("ResearchGate", "abstract page", "https://www.researchgate.net/publication/220365399",
     "Control: known login wall"),
]

def expected_status(url_label):
    """What a complete read of this URL yields. An "abstract page" carries
    only metadata and the abstract by design (the body sits behind a PDF
    link), so ABSTRACT_ONLY is the complete result there; every other label
    (full-text page/HTML/reader, PDF) promises the paper body."""
    return "ABSTRACT_ONLY" if url_label.startswith("abstract page") else "FULL_TEXT"


ICON = {
    "FULL_TEXT": "✅",
    "ABSTRACT_ONLY": "⚠️",
    "OVERFLOW": "📦",
    "BLOCKED": "🚫",
    "ERROR": "❌",
}

STATUS_ORDER = ["FULL_TEXT", "ABSTRACT_ONLY", "OVERFLOW", "BLOCKED", "ERROR"]

CURL_COMMAND = 'curl -s -o /dev/null -w "%{{http_code}}" -L --max-time 20 -A "Mozilla/5.0" "{url}"'


def select_tests(match, limit=None):
    """TESTS whose provider, label, URL or description contains `match` (case ignored)."""
    selected = TESTS
    if match:
        needle = match.lower()
        selected = [t for t in selected if any(needle in field.lower() for field in t)]
    if limit is not None:
        selected = selected[:limit]
    return selected


def curl_http_code(url):
    """HTTP code a naive `curl -A "Mozilla/5.0"` gets (the baseline column), None on failure."""
    import subprocess

    cmd = ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-L",
           "--max-time", "20", "-A", "Mozilla/5.0", url]
    out = subprocess.run(cmd, capture_output=True, text=True, check=False).stdout.strip()
    return int(out) if out.isdigit() and out != "000" else None


def merge_results(path, results):
    """Rows of the JSON at `path`, with each row of `results` replacing the row
    of the same (provider, url_label), ordered as in TESTS. Lets a partial
    (`--match`) run update a dataset instead of overwriting it."""
    import json
    from pathlib import Path

    path = Path(path)
    old = json.loads(path.read_text())["results"] if path.exists() else []
    def key(r):
        return (r["provider"], r["url_label"])

    rows = {key(r): r for r in old} | {key(r): r for r in results}
    order = {(t[0], t[1]): i for i, t in enumerate(TESTS)}
    return sorted(rows.values(), key=lambda r: order.get(key(r), len(order)))


# Providers that copy papers from elsewhere by design: their paper need not be provider-only.
MIRROR_PROVIDERS = ("ar5iv", "PubMed Central", "Europe PMC", "CORE", "Semantic Scholar", "Internet Archive",
                    "ResearchGate")

# The title of each provider's paper(s) in TESTS, for provider_only_check.py.
PAPER_TITLES = {
    "arXiv": "GPT-4 Technical Report",
    "bioRxiv": "Protein complex prediction with AlphaFold-Multimer",
    "medRxiv": "OASIS-3: Longitudinal Neuroimaging, Clinical, and Cognitive Dataset for Normal Aging and Alzheimer "
               "Disease",
    "SSRN": "ChatGPT User Experience: Implications for Education",
    "TechRxiv": "A Survey on Large Language Models: Applications, Challenges, Limitations, and Practical Usage",
    "ChemRxiv": "g-xTB: A General-Purpose Extended Tight-Binding Electronic Structure Method For the Elements H to "
                "Lr (Z=1–103)",
    "PsyArXiv": "ggsignif: R Package for Displaying Significance Brackets for 'ggplot2'",
    "EarthArXiv": "Commercial-Scale Demonstration of a First-of-a-Kind Enhanced Geothermal System",
    "OSF Preprints": "Inequality in homeschooling during the Corona crisis in the Netherlands. First results from "
                     "the LISS Panel",
    "PhilArchive": "World Models in LLMs: Representing Causes and Principles",
    "PREPRINTS.org": "Detection of Coronavirus Disease (COVID-19) Based on Deep Features",
    "Zenodo": "«paaradox»: Eine intersektionale Analyse zum Einfluss gesellschaftlicher Narrative der "
              "Beziehungsgestaltung auf die Paarberatung",
    "figshare": "“I am considering leaving soon” – Turnover Intentions of Academic Librarians in Zimbabwe",
    "HAL": "Data Collection Methods and Tools for Research; A Step-by-Step Guide to Choose Data Collection Technique "
           "for Academic and Business Research Projects",
    "DIVA Portal": "Ablation Programming for Machine Learning",
    "PLOS ONE": "A simple method to assess and report thematic saturation in qualitative research",
    "eLife": "How to measure and evaluate binding affinities",
    "F1000Research": "GFF Utilities: GffRead and GffCompare",
    "PeerJ": "The impact of artificial intelligence in medicine on the future role of the physician",
    "OpenReview": "Multi-Agent AI System for Pharmaceutical Commercial Forecasting: GPT-5 Orchestration with "
                  "Specialized Agent Architecture",
    "IEEE Xplore": "Imbalanced Data Problem in Machine Learning: A Review",
    "ACM DL": "Deep learning for AI",
    "ACL Anthology": "One Cannot Stand for Everyone! Leveraging Multiple User Simulators to train Task-oriented "
                     "Dialogue Systems",
    "NeurIPS": "Personalized Federated Learning with Theoretical Guarantees: A Model-Agnostic Meta-Learning Approach",
}

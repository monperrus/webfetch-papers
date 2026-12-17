#!/usr/bin/env python3
"""Shared test matrix and status metadata for paper accessibility harnesses."""

TESTS = [
    ("arXiv", "abstract page", "https://arxiv.org/abs/1706.03762",
     "Attention Is All You Need - control: abstract only"),
    ("arXiv", "full-text HTML", "https://arxiv.org/html/1706.03762",
     "Attention Is All You Need - HTML"),
    ("arXiv", "PDF", "https://arxiv.org/pdf/1706.03762",
     "Attention Is All You Need - PDF"),
    ("ar5iv", "full-text HTML", "https://ar5iv.labs.arxiv.org/html/1706.03762",
     "arXiv HTML mirror - same paper"),
    ("bioRxiv", "full-text HTML", "https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full",
     "A COVID-19 preprint (SARS-CoV-2 genome)"),
    ("bioRxiv", "PDF", "https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full.pdf",
     "Same preprint - PDF"),
    ("medRxiv", "full-text HTML", "https://www.medrxiv.org/content/10.1101/2020.04.09.20059360v1.full",
     "A COVID-19 clinical preprint"),
    ("SSRN", "abstract page", "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4573321",
     "Navigating the Jagged Technological Frontier (HBS working paper, SSRN 2023)"),
    ("SSRN", "PDF", "https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=4573321&mirid=1",
     "Same paper - SSRN download link (a fresh session is redirected to the abstract page)"),
    ("TechRxiv", "abstract page", "https://www.techrxiv.org/users/992754/articles/1371968-dual-processor-architectural-approaches-to-distributed-processing-in-embedded-robotics",
     "Dual-Processor Architectural Approaches to Distributed Processing in Embedded Robotics (TechRxiv, 2025)"),
    ("TechRxiv", "PDF", "https://www.techrxiv.org/doi/pdf/10.36227/techrxiv.176650290.00170058/v1",
     "Same preprint - PDF"),
    ("ChemRxiv", "abstract page", "https://chemrxiv.org/engage/chemrxiv/article-details/66a8c11bc9c6a5c07a7a59c0",
     "A multi-agent-driven robotic AI chemist enabling autonomous chemical research on demand (ChemRxiv, 2024)"),
    ("ChemRxiv", "PDF", "https://chemrxiv.org/doi/pdf/10.26434/chemrxiv-2024-w953h-v2",
     "Same preprint - PDF"),
    ("PsyArXiv", "abstract page", "https://psyarxiv.com/tgzdk/",
     "We don't know what you did last summer: transparent reporting of RT pre-processing (PsyArXiv 2022, OSF-backed)"),
    ("PsyArXiv", "PDF", "https://osf.io/download/tgzdk/",
     "Same preprint - PDF (OSF download)"),
    ("EarthArXiv", "abstract page", "https://eartharxiv.org/repository/view/5000/",
     "Future Temperature Related Deaths in the U.S. (EarthArXiv)"),
    ("EarthArXiv", "PDF", "https://eartharxiv.org/repository/object/5000/download/9912/",
     "Same preprint - PDF"),
    ("OSF Preprints", "abstract page", "https://osf.io/preprints/socarxiv/hcnfg",
     "Equivalent approaches to unobserved heterogeneity in cross-lagged panel models (SocArXiv 2020)"),
    ("OSF Preprints", "PDF", "https://osf.io/download/hcnfg/",
     "Same preprint - PDF (OSF download)"),
    ("PhilArchive", "abstract page", "https://philarchive.org/rec/DUSWLH",
     "World Models in LLMs: Representing Causes and Principles (PhilArchive)"),
    ("PhilArchive", "PDF", "https://philarchive.org/archive/DUSWLH",
     "Same paper - PhilArchive PDF"),
    ("PREPRINTS.org", "abstract page", "https://www.preprints.org/manuscript/202001.0009/v1",
     "Multi-disciplinary preprint"),
    ("PREPRINTS.org", "PDF", "https://www.preprints.org/frontend/manuscript/c739e254736f5f604c2a4686fca1fe46/download_pub",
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
    ("figshare", "PDF download", "https://figshare.com/ndownloader/articles/25674000/versions/1",
     "figshare ndownloader direct link"),
    ("HAL", "abstract page", "https://hal.science/hal-04582397",
     "HAL Science record"),
    ("HAL", "PDF direct", "https://hal.science/hal-04582397/document",
     "HAL PDF direct link"),
    ("DIVA Portal", "PDF direct", "https://kth.diva-portal.org/smash/get/diva2:1953484/FULLTEXT01.pdf",
     "KTH DIVA - PDF direct"),
    ("CORE", "full-text reader", "https://core.ac.uk/reader/656680140",
     "HInter: Exposing Hidden Intersectional Bias in LLMs (CORE-hosted PDF in reader)"),
    ("Europe PMC", "abstract page", "https://europepmc.org/article/PPR/PPR155699",
     "Europe PMC article"),
    ("Europe PMC", "full-text page", "https://europepmc.org/article/PMC/PMC7386622",
     "Europe PMC full-text view of the PubMed Central article"),
    ("PubMed Central", "full-text page", "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7386622/",
     "NIH PMC - static HTML"),
    ("PLOS ONE", "full-text page", "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0230068",
     "PLOS ONE article"),
    ("eLife", "full-text page", "https://elifesciences.org/articles/84478",
     "eLife article"),
    ("F1000Research", "full-text page", "https://f1000research.com/articles/9-58",
     "F1000Research article"),
    ("PeerJ", "full-text page", "https://peerj.com/articles/13500/",
     "PeerJ article"),
    ("OpenReview", "abstract page (forum)", "https://openreview.net/forum?id=rJ4km2R5t7",
     "ICLR submission (OpenReview)"),
    ("OpenReview", "PDF", "https://openreview.net/pdf?id=rJ4km2R5t7",
     "OpenReview PDF"),
    ("IEEE Xplore", "full-text page", "https://ieeexplore.ieee.org/document/10845793/",
     "IEEE Access 2025 open-access paper (DOI 10.1109/ACCESS.2025.3531662)"),
    ("IEEE Xplore", "PDF (stamp)", "https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=10845793",
     "Same IEEE Access 2025 paper - stamp PDF link"),
    ("ACM DL", "abstract page", "https://dl.acm.org/doi/10.1145/1294261.1294281",
     "Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"),
    ("ACM DL", "PDF", "https://dl.acm.org/doi/pdf/10.1145/1294261.1294281",
     "Dynamo paper - ACM DL PDF link"),
    ("ACL Anthology", "abstract page", "https://aclanthology.org/2023.acl-long.1/",
     "ACL 2023 paper"),
    ("ACL Anthology", "PDF", "https://aclanthology.org/2023.acl-long.1.pdf",
     "ACL 2023 PDF"),
    ("NeurIPS", "PDF", "https://proceedings.neurips.cc/paper_files/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf",
     "NeurIPS 2017 - Attention paper (full paper PDF)"),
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
    "arXiv": "Attention Is All You Need",
    "bioRxiv": "The species Severe acute respiratory syndrome-related coronavirus: classifying 2019-nCoV "
               "and naming it SARS-CoV-2",
    "medRxiv": "Testing of asymptomatic individuals for fast feedback-control of COVID-19 pandemic",
    "SSRN": "Navigating the Jagged Technological Frontier: Field Experimental Evidence of the Effects of "
            "Artificial Intelligence on Knowledge Worker Productivity and Quality",
    "TechRxiv": "Dual-Processor Architectural Approaches to Distributed Processing in Embedded Robotics",
    "ChemRxiv": "A Multiagent-Driven Robotic AI Chemist Enabling Autonomous Chemical Research On Demand",
    "PsyArXiv": "We don't know what you did last summer. On the importance of transparent reporting of "
                "reaction time data pre-processing",
    "EarthArXiv": "Future Temperature Related Deaths in the U.S.",
    "OSF Preprints": "Equivalent approaches to dealing with unobserved heterogeneity in cross-lagged panel models? "
                     "Investigating the benefits and drawbacks of the latent curve model with structured residuals "
                     "and the random intercept cross-lagged panel model.",
    "PhilArchive": "World Models in LLMs: Representing Causes and Principles",
    "PREPRINTS.org": "Imatinib Sets Pericyte Mosaic in the Retina",
    "Zenodo": "«paaradox»: Eine intersektionale Analyse zum Einfluss gesellschaftlicher Narrative der "
              "Beziehungsgestaltung auf die Paarberatung",
    "figshare": "A Multifunctional Additive Based on the Cation–Anion Synergistic Effect for Highly Stable Zinc "
                "Metal Anodes",
    "PLOS ONE": "Influence of competition on performance factors in under-19 soccer players at national league level",
    "F1000Research": "Current routines for antibiotic prophylaxis prior to transrectal prostate biopsy: a national "
                     "survey to all urology clinics in Sweden",
    "PeerJ": "Prevalence of food addiction using the Yale-C scale in Mexican children with overweight and obesity",
    "IEEE Xplore": "Imbalanced Data Problem in Machine Learning: A Review",
    "ACM DL": "Dynamo: amazon's highly available key-value store",
    "ACL Anthology": "One Cannot Stand for Everyone! Leveraging Multiple User Simulators to train Task-oriented "
                     "Dialogue Systems",
    "NeurIPS": "Attention Is All You Need",
}

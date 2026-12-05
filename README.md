# <div align="center">🎻 PaperOrchestra: A Multi-Agent Framework for Automated AI Research Paper Writing</div>
<div align="center">Yiwen Song<sup>1</sup>, Yale Song<sup>1</sup>, Tomas Pfister<sup>1</sup>, and Jinsung Yoon<sup>1</sup></div>
<div align="center"><sup>1</sup>Google Cloud AI Research</div>
<br><br>

## RadhiantAi research trial fork

This fork supports OpenAI, Anthropic, Gemini and OpenAI-compatible endpoints. Writing, review and literature ranking can use different models. It removes generated-code execution and automatic email delivery. Outputs require human review.

For existing manuscripts, [PROJECT_WORKFLOW.md](PROJECT_WORKFLOW.md) covers source
recovery, tracked edits, conditional author questions, approved results, image
provenance and checked Word/PDF review packs. The host-assisted route uses the
current chat's retrieved evidence without making model API calls.

[Workbook evidence and consistency checks](docs/workbook-evidence-review.md) covers
native Excel extraction, claims linked to results, caption-label comparisons and
explicit document history. These checks also work entirely offline.

[Offline trial review](docs/blinded-trial-checks.md) adds structural source
allocation, continuous-measurement analysis, per-document panel locations and
explicit manuscript completeness expectations.

[Trial evaluation and reviewer decisions](docs/trial-evaluation.md) adds evidence-bound
workbook and interpretation reviews, frozen protocols and candidate packs, explicit
reference unblinding, comparison reports and calculation-linked statistical figures.

[REVIEW_WORKBENCH.md](REVIEW_WORKBENCH.md) covers the complete local review screen,
OCR, reproducible aggregate analyses and journal checks. Networking is **offline by
default**. An authorised live run must explicitly set `PAPER_NETWORK_MODE=online`;
this applies even to free or local model endpoints.

[RECOVERY_AND_COAUTHORS.md](RECOVERY_AND_COAUTHORS.md) covers automatic snapshots,
checked private backups and restore, the desktop launcher, returned Word reviews,
additional statistical designs, real Office regression checks and reviewed
dependency maintenance.

Read [RELIABILITY.md](RELIABILITY.md) for setup, saved runs, spending limits and verification; [DISCOVERY.md](DISCOVERY.md) covers literature sources. [FORK_NOTES.md](FORK_NOTES.md) summarises the fork. The upstream authors listed above created PaperOrchestra; this fork is independently modified.

Run the [portable offline validation](docs/offline-validation.md) with
`python tools/offline_validation.py`. It includes real OCR and LibreOffice checks.
Use the [CI recovery guide](docs/ci-recovery.md) when GitHub workflows do not start
or successful runs are absent from a PR's required checks.


PaperOrchestra is a multi-agent framework for automated AI research paper writing. It transforms pre-writing materials (ideas, experimental logs and supplied figures) into draft LaTeX manuscripts, including literature synthesis.

Its agents handle outline generation, literature review, section writing and content refinement. The upstream architecture diagram below also shows plotting, which is disabled in this fork.

<div align="center">
  <img src="assets/overview.png" alt="PaperOrchestra Overview" width="90%"/>
</div>

## Key Features

- **Multi-Agent Pipeline**: Orchestrates agents for outline generation, literature review, section writing and content refinement.
- **Comprehensive Literature Synthesis**: Automatically searches, prioritizes, and integrates relevant literature into the manuscript.
- **Figures**: Uses supplied figures. Automatic figure generation is disabled in this fork.
- **LaTeX Automation**: Produces draft LaTeX manuscripts adhering to target conference templates.

## Installation

1. **Environment**: Use Python 3.14 in a virtual environment and install `requirements-lock.txt`. It pins the versions used for validation.
2. **Models**: Copy `.env.example` to `.env` and `model-policy.example.json` to `model-policy.json`. Set selected model credentials, capabilities, token limits, current prices and an authorised spending ceiling. See [RELIABILITY.md](RELIABILITY.md).
3. **Compilation**: Run Docker and build the local TeX image with `docker build -f docker/tex.Dockerfile -t paper-orchestra-tex:local .`. The application compiles in an isolated container; it does not compile generated TeX directly on the host.

## Dataset

The dataset used for paper generation is **not included** in this code repository. It will be released separately at a later date.
Once available, you should download the dataset and place it under the `datasets/` directory.

## Usage

You can run the paper generation pipeline using the provided bash script or directly via the Python CLI.

### Using the Bash Script
```bash
./paper_writing_cli.sh
```

### Using the Python CLI directly
```bash
python paper_writing_cli.py \
  --raw_materials_dir /path_to_your_raw_materials/ \
  --latex_template_dir /path_to_your_latex_template/ \
  --output_dir /path_to_your_output_folder/ \
  --writer_model_name openai:YOUR_MODEL_ID
```

### Key Arguments
*   `--raw_materials_dir`: (Required) Directory containing the raw materials (e.g., idea and experimental log).
*   `--latex_template_dir`: (Required) Directory containing the LaTeX template (e.g., `templates/cvpr2025`).
*   `--output_dir`: Directory to output the generated paper. If not specified, an automatic folder with a timestamp is created.
*   `--use_plotting`: Retained for compatibility. `true` is rejected; supply checked figures instead.
*   `--writer_model_name`: LLM for writer and literature agents.
*   `--reflection_model_name`: Model for review and refinement; defaults to the writer.
*   `--search_model_name`: Model for ranking retrieved records; defaults to the writer.

* `--literature_sources`: Comma-separated source names. Defaults to PubMed, OpenAlex, Semantic Scholar and Crossref.
* `--resume_run`: Resume a saved run after checking unchanged inputs and completed output hashes.

Outputs are saved under `output_dir/runs/<run-id>`. The general medical template is `templates/medical`; outputs include an editable Word draft and an evidence-review table.

### Interactive Demo

We provide an interactive Streamlit demo for the paper generation pipeline. For instructions on how to run and use it, please refer to the [README.md](frontend/README.md) in the `frontend` directory.

## Project Structure

*   `autoraters/`: Contains scripts for automated evaluation.
*   `methods/`: Core logic for agents and pipeline execution.
*   `templates/`: LaTeX templates for target conferences, you can add your own template by creating a new subfolder under this directory.
*   `utils/`: Utility functions for API calls, PDF handling, etc.

## Citation

If you find this repo or our paper helpful, please cite it as follows:

```bibtex
@article{song2026paperorchestra,
  title={PaperOrchestra: A Multi-Agent Framework for Automated AI Research Paper Writing},
  author={Song, Yiwen and Song, Yale and Pfister, Tomas and Yoon, Jinsung},
  journal={arXiv preprint arXiv:2604.05018},
  year={2026}
}
```

# Disclaimer

This is not an officially supported Google product.
# Research review additions

See [RESEARCH_REVIEW.md](RESEARCH_REVIEW.md) for the offline quality benchmark,
aggregate numerical checks, evidence review, controlled revisions, paginated
discovery, optional read-only web/Zotero/MCP adapters, PMC passages and publication
status checks. The chat-assisted exchange can review a manuscript without model
API calls. Keep private research inputs outside this public checkout.

The [offline trial guide](docs/blinded-trial-checks.md) covers strict blinded
intake, calculation-linked continuous values in Word prose/tables, and controlled
legacy XLS conversion. These are available in the review interface and project
CLI. Strict mode is opt-in for new projects; XLS conversion currently requires
installed Excel on Windows. Visual and scientific review remain human decisions.

The [source readiness and agreement guide](docs/evidence-readiness.md) covers
the required source checklist for new protocol freezes, explicit cohort flows,
paired continuous agreement analysis, linked bias/ICC figures and quantitative
claim checks. Declared source gaps remain visible; numerical checks do not grant
scientific or author approval. All controls work offline.

The [post-unblinding review guide](docs/post-unblinding-review.md) covers separate
reconciliation workspaces, historical evidence beside current author questions,
figure version correspondence, file-bound visual PDF checks and streamed
encrypted recovery archives. Sealed candidates remain unchanged.

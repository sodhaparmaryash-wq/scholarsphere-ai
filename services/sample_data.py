"""Synthetic, clearly labelled academic records for local demonstration and tests.

These are NOT real publications: no real DOIs, ORCIDs or external results are invented.
Every sample record has a generated PDF so preview, download, chunking, FAISS search,
RAG page citations and graph analytics all run on real local files.
"""
import pymupdf
from pathlib import Path

SAMPLE_RECORDS = [
    {
        "key": "ai-agri-01",
        "title": "Explainable Machine Learning for Precision Crop Disease Detection",
        "authors": ["Ananya Deshmukh", "Rohan Kulkarni"],
        "institution": "National Institute of Agricultural Informatics",
        "department": "Department of Computational Agriculture",
        "year": 2023,
        "subjects": ["Artificial Intelligence", "Agriculture"],
        "keywords": ["crop disease", "convolutional neural network", "explainable AI", "precision agriculture", "leaf imaging"],
        "abstract": "Early detection of foliar disease is essential for reducing crop loss. We evaluate an explainable convolutional neural network trained on locally acquired leaf images and compare gradient-based saliency explanations with expert agronomist annotations. The model improves top-1 classification accuracy over a classical colour-histogram baseline while highlighting lesion regions that align with expert judgement.",
        "methodology": "We collected 4,800 leaf images across three cropping seasons and split them by field site to avoid spatial leakage. Images were resized to 224 by 224 pixels and augmented with rotation and brightness jitter. A compact residual convolutional network was trained with focal loss, and saliency maps were produced with Grad-CAM. Five agronomists independently rated the alignment of highlighted regions with visible lesions.",
        "findings": "The residual model achieved 91.4 percent accuracy on the held-out field sites, compared with 76.8 percent for the colour-histogram baseline. Grad-CAM overlays overlapped expert lesion boxes in 82 percent of reviewed cases. Failure cases concentrated on late-stage necrosis where multiple symptoms overlapped.",
        "limitations": "The dataset covers only three crop species from one climatic region, and seasonal transfer to other geographies remains untested. Illumination variations under field conditions reduce confidence on low-resolution mobile captures.",
        "conclusion": "Explainable image classifiers can support agronomist decision-making when explanations are validated by domain experts. Multi-region datasets and on-device calibration are required before routine deployment.",
    },
    {
        "key": "ai-agri-02",
        "title": "Soil Moisture Forecasting with Hybrid Temporal Networks and Weather Signals",
        "authors": ["Meera Iyer", "Ananya Deshmukh", "Suresh Patil"],
        "institution": "National Institute of Agricultural Informatics",
        "department": "Department of Computational Agriculture",
        "year": 2024,
        "subjects": ["Artificial Intelligence", "Agriculture", "Climate Science"],
        "keywords": ["soil moisture", "temporal networks", "irrigation scheduling", "weather forecasting", "sensors"],
        "abstract": "Accurate short-horizon soil moisture forecasts enable water-efficient irrigation. This study couples a temporal convolutional encoder with meteorological forecasts from a numerical weather model and evaluates seven-day predictions at ten sensor stations.",
        "methodology": "Hourly soil moisture, rainfall, air temperature, solar radiation and wind speed were aggregated from ten stations over two years. A temporal convolutional network with an attention gate ingested 72-hour windows and predicted moisture at 24, 48 and 72 hours. Baselines included persistence and a gradient-boosted tree model.",
        "findings": "The hybrid model reduced root mean square error by 19 percent relative to the gradient-boosted baseline at 48 hours. Including numerical weather forecasts gave the largest gain during rain onset events. Sensor drift at two stations degraded performance after heavy rainfall.",
        "limitations": "Results depend on reliable telemetry; stations without calibrated probes require transfer learning. The study does not model groundwater recharge or crop-specific root uptake in detail.",
        "conclusion": "Hybrid temporal models combined with weather signals are practical for irrigation advisory services, provided sensor calibration is maintained.",
    },
    {
        "key": "ai-agri-03",
        "title": "A Survey of Federated Learning for Decentralized Agricultural Data",
        "authors": ["Rohan Kulkarni", "Priya Nair"],
        "institution": "Center for Rural Computing",
        "department": "Data Systems Lab",
        "year": 2025,
        "subjects": ["Artificial Intelligence", "Agriculture", "Information Systems"],
        "keywords": ["federated learning", "privacy", "agricultural data", "edge computing", "survey"],
        "abstract": "Farm-level data are sensitive and geographically fragmented. We survey federated learning architectures that allow model training across cooperatives without centralising raw farm records, and categorise communication, privacy and heterogeneity challenges.",
        "methodology": "We screened 140 publications from 2019 to 2025 and selected 42 that evaluated federated aggregation in farming or livestock settings. Papers were coded by aggregation algorithm, privacy mechanism, data heterogeneity and evaluation realism.",
        "findings": "Most evaluated systems use FedAvg or FedProx with differential privacy applied to client updates. Non-identical data distributions across farms remain the dominant accuracy bottleneck. Only nine studies were tested on real deployed devices.",
        "limitations": "Publication bias towards positive results and the absence of standard benchmarks limit cross-paper comparison.",
        "conclusion": "Federated learning is promising for cooperative analytics, but realistic cross-farm benchmarks and secure aggregation standards are still needed.",
    },
    {
        "key": "nlp-01",
        "title": "Domain-Adaptive Sentence Embeddings for Scholarly Document Retrieval",
        "authors": ["Kavya Menon", "Arjun Bhat"],
        "institution": "Institute of Digital Knowledge Systems",
        "department": "Language Technologies Group",
        "year": 2024,
        "subjects": ["Natural Language Processing", "Information Systems"],
        "keywords": ["sentence embeddings", "semantic search", "information retrieval", "academic corpora", "contrastive learning"],
        "abstract": "General-purpose sentence encoders often under-rank discipline-specific terminology. We fine-tune a compact bi-encoder on title-abstract and citation pairs from an open academic corpus and measure retrieval precision across five subjects.",
        "methodology": "Training pairs were constructed from title-abstract alignments and manually verified related-paper judgements. We used in-batch negatives with temperature-scaled contrastive loss and evaluated with normalised cosine similarity over a FAISS flat index.",
        "findings": "Domain adaptation improved recall at ten by 14.2 points on average compared with the unadapted encoder. Gains were largest in materials science and clinical terminology, while general queries saw smaller improvements.",
        "limitations": "Fine-tuning requires curated positive pairs which are scarce for emerging interdisciplinary topics. The evaluation corpus is limited to English-language records.",
        "conclusion": "Contrastive domain adaptation is an effective, low-cost route to better scholarly retrieval when curated pairs are available.",
    },
    {
        "key": "nlp-02",
        "title": "Grounded Question Answering over Research PDFs with Retrieval Augmentation",
        "authors": ["Arjun Bhat", "Neha Sharma"],
        "institution": "Institute of Digital Knowledge Systems",
        "department": "Language Technologies Group",
        "year": 2025,
        "subjects": ["Natural Language Processing", "Artificial Intelligence"],
        "keywords": ["retrieval augmented generation", "question answering", "citation grounding", "PDF chunking", "hallucination"],
        "abstract": "Research assistants must not fabricate citations. We describe a retrieval-augmented pipeline that keeps page-level provenance for every chunk, requires every claim to be supported by retrieved text, and abstains when evidence is insufficient.",
        "methodology": "PDFs were parsed page by page into overlapping chunks carrying document identifiers and page numbers. Query embeddings were matched by cosine similarity in FAISS, top-k chunks were passed to a language model with strict instruction to cite chunk identifiers, and an abstention rule was applied when similarity fell below a calibrated threshold.",
        "findings": "Provenance-preserving chunking allowed 96 percent of generated statements to be traced to an exact page. Explicit abstention reduced unsupported answers from 18 percent to 3 percent in a 120-question evaluation.",
        "limitations": "Tables, figures and mathematical notation remain poorly handled by plain text extraction. Similarity thresholds require recalibration when the document corpus changes substantially.",
        "conclusion": "Page-level retrieval with calibrated abstention is essential for trustworthy academic assistants.",
    },
    {
        "key": "nlp-03",
        "title": "Automated Keyword Extraction from Abstracts: A Comparative Evaluation",
        "authors": ["Neha Sharma", "Kavya Menon"],
        "institution": "Institute of Digital Knowledge Systems",
        "department": "Language Technologies Group",
        "year": 2022,
        "subjects": ["Natural Language Processing", "Information Systems"],
        "keywords": ["keyword extraction", "TF-IDF", "RAKE", "abstracts", "evaluation"],
        "abstract": "We compare unsupervised keyword extraction methods on 1,200 author-tagged abstracts and analyse the trade-off between precision and vocabulary coverage.",
        "methodology": "Author-provided keywords were treated as reference sets. TF-IDF, RAKE, TextRank-inspired graph scoring and a lightweight frequency-bigram baseline were evaluated using precision at ten, recall and F1.",
        "findings": "The frequency-bigram baseline was competitive with graph-based scoring and outperformed raw TF-IDF on short abstracts. All methods struggled with multi-word phrases that authors express differently in metadata.",
        "limitations": "Author keywords are noisy ground truth and vary strongly by editorial policy across journals.",
        "conclusion": "Simple unsupervised methods remain a defensible default for repository indexing when training data are unavailable.",
    },
    {
        "key": "kg-01",
        "title": "Constructing Academic Knowledge Graphs from Institutional Repositories",
        "authors": ["Siddharth Rao", "Fatima Sheikh"],
        "institution": "Center for Open Scholarship",
        "department": "Metadata Engineering Unit",
        "year": 2023,
        "subjects": ["Information Systems", "Artificial Intelligence"],
        "keywords": ["knowledge graph", "institutional repository", "Ontology", "linked data", "Dublin Core"],
        "abstract": "Institutional repositories hold rich but fragmented metadata. We map Dublin Core records into a typed property graph connecting researchers, publications, departments, subjects and keywords, then evaluate link discovery quality.",
        "methodology": "Metadata from five repository feeds were normalised, deduplicated by DOI and title similarity, and loaded as nodes and relationships in a graph database. Affiliation strings were resolved with a curated institutional dictionary.",
        "findings": "Graph-based co-author traversal surfaced 34 previously unrecorded inter-departmental collaborations. Normalisation of affiliation variants increased institution-link precision from 71 to 93 percent.",
        "limitations": "Name disambiguation remains error-prone for common names without ORCID identifiers.",
        "conclusion": "Typed knowledge graphs add substantial discovery value to Dublin Core repositories when identity resolution is handled carefully.",
    },
    {
        "key": "kg-02",
        "title": "ORCID-Enabled Author Disambiguation in Multi-Institution Collections",
        "authors": ["Fatima Sheikh", "Vikram Joshi"],
        "institution": "Center for Open Scholarship",
        "department": "Metadata Engineering Unit",
        "year": 2025,
        "subjects": ["Information Systems"],
        "keywords": ["ORCID", "author disambiguation", "metadata quality", "digital libraries", "identity resolution"],
        "abstract": "Author name collisions distort collaboration analytics. We evaluate a deterministic identity-resolution pipeline that prioritises ORCID identifiers and falls back to affiliation and co-author graph features.",
        "methodology": "A manually curated set of 2,400 author mentions was used to measure precision and recall of deterministic ORCID matching, probabilistic name-affiliation matching and graph-clustering approaches.",
        "findings": "ORCID matching achieved 99.1 percent precision where identifiers were present, covering 61 percent of mentions. Fallback graph features reached 84 percent precision on the remaining records.",
        "limitations": "Coverage of ORCID identifiers varies widely by discipline and publication age, and self-declared affiliations can be stale.",
        "conclusion": "Identifier-first resolution combined with conservative graph fallback is suitable for production repository cleaning.",
    },
    {
        "key": "interop-01",
        "title": "OAI-PMH Harvesting Architectures for Federated Digital Libraries",
        "authors": ["Vikram Joshi", "Siddharth Rao"],
        "institution": "Center for Open Scholarship",
        "department": "Metadata Engineering Unit",
        "year": 2021,
        "subjects": ["Information Systems"],
        "keywords": ["OAI-PMH", "harvesting", "Dublin Core", "interoperability", "federation"],
        "abstract": "The Open Archives Initiative Protocol for Metadata Harvesting remains a practical foundation for metadata exchange. We analyse incremental harvesting strategies, resumption tokens and error recovery across heterogeneous repositories.",
        "methodology": "We implemented a compliant harvester and data provider against six test repositories, measuring completeness under network failures, timestamp drift and malformed XML responses.",
        "findings": "Datestamp-based incremental harvesting reduced transferred records by 88 percent on weekly runs. Explicit handling of resumption-token expiration prevented silent record loss.",
        "limitations": "Provider implementations differ in datestamp precision and deleted-record semantics, requiring conservative full re-harvests periodically.",
        "conclusion": "Careful datestamp management and validation make OAI-PMH reliable for federated catalogues.",
    },
    {
        "key": "climate-01",
        "title": "Urban Heat Island Mitigation through Reflective Roof Materials",
        "authors": ["Priya Nair", "Devika Krishnan"],
        "institution": "School of Environmental Studies",
        "department": "Urban Climate Laboratory",
        "year": 2022,
        "subjects": ["Climate Science", "Materials Science"],
        "keywords": ["urban heat island", "cool roofs", "solar reflectance", "surface temperature", "mitigation"],
        "abstract": "High-albedo roof coatings reduce surface temperatures in dense urban districts. We quantify cooling effects using satellite thermal imagery and street-level sensors over two summer seasons.",
        "methodology": "Twelve residential blocks were retrofitted with reflective coatings while twelve comparable blocks served as controls. Land surface temperature was derived from thermal satellite scenes and cross-checked against fixed sensors.",
        "findings": "Treated roofs showed an average daytime surface temperature reduction of 8.3 degrees Celsius. Near-surface air temperature fell by 0.9 degrees Celsius in the afternoon, with larger effects on lower-rise buildings.",
        "limitations": "Winter performance and occupant comfort trade-offs were not measured, and coating ageing beyond two seasons is unknown.",
        "conclusion": "Cool-roof programmes deliver measurable local cooling but should be paired with shading and insulation measures.",
    },
    {
        "key": "climate-02",
        "title": "Assessing Monsoon Rainfall Variability with Regional Climate Models",
        "authors": ["Devika Krishnan", "Suresh Patil"],
        "institution": "School of Environmental Studies",
        "department": "Urban Climate Laboratory",
        "year": 2024,
        "subjects": ["Climate Science", "Agriculture"],
        "keywords": ["monsoon", "regional climate model", "rainfall variability", "bias correction", "agriculture"],
        "abstract": "Regional climate projections inform planting calendars, but systematic rainfall bias limits direct use. We evaluate quantile-mapping bias correction against station observations for a 30-year historical period.",
        "methodology": "Two regional model runs at 25 kilometre resolution were compared with 68 rain-gauge records. Quantile mapping was fitted on 1985-2004 and validated on 2005-2014 using seasonal accumulation and wet-day frequency metrics.",
        "findings": "Bias correction reduced seasonal rainfall error by 42 percent and improved wet-day frequency representation. Extreme daily rainfall remained under-estimated by 11 percent after correction.",
        "limitations": "Station density is uneven across hilly regions, and stationarity of the bias correction is uncertain under future warming.",
        "conclusion": "Bias-corrected regional projections are useful for tactical planning but require uncertainty envelopes for extreme events.",
    },
    {
        "key": "health-01",
        "title": "Clinical Text Classification for Early Triage of Public Health Reports",
        "authors": ["Dr. Kavita Menon", "Rahul Verma"],
        "institution": "Institute for Health Informatics",
        "department": "Clinical NLP Division",
        "year": 2023,
        "subjects": ["Public Health", "Natural Language Processing"],
        "keywords": ["clinical text", "triage", "public health", "classification", "privacy"],
        "abstract": "We examine transformer-based classifiers for prioritising free-text public health reports while preserving patient privacy through de-identification prior to model training.",
        "methodology": "De-identified reports from a regional surveillance programme were annotated by two clinicians for urgency categories. A compact transformer encoder was fine-tuned and compared with a regularised linear model on a held-out district split.",
        "findings": "The transformer model reached 0.86 macro F1 versus 0.79 for the linear baseline. Inter-annotator agreement was moderate (Cohen's kappa 0.72), highlighting ambiguous triage categories.",
        "limitations": "Single-region data limit external validity, and de-identification may remove clinically relevant location or demographic context.",
        "conclusion": "Automated triage can assist surveillance teams but must include clinician review and careful privacy governance.",
    },
    {
        "key": "health-02",
        "title": "Spatial Analysis of Vaccination Coverage and Accessibility Barriers",
        "authors": ["Rahul Verma", "Aisha Rahman"],
        "institution": "Institute for Health Informatics",
        "department": "Population Health Analytics",
        "year": 2025,
        "subjects": ["Public Health", "Information Systems"],
        "keywords": ["vaccination coverage", "spatial analysis", "accessibility", "equity", "GIS"],
        "abstract": "District-level vaccination averages can mask local pockets of low uptake. We combine clinic locations, travel time estimates and coverage records to identify accessibility barriers.",
        "methodology": "We built a road-network travel-time surface to clinics and joined it with ward-level immunisation records. Spatial autocorrelation and bivariate regression identified clusters of low coverage and long travel time.",
        "findings": "Wards more than 45 minutes from a clinic had 16 percentage points lower coverage after adjusting for population density. Two urban clusters showed low coverage despite short travel times, suggesting non-geographic barriers.",
        "limitations": "Immunisation registers may under-count informal-sector doses, and road-network data omit seasonal accessibility changes.",
        "conclusion": "Travel-time modelling complements administrative averages and helps target outreach more precisely.",
    },
    {
        "key": "energy-01",
        "title": "Solar Photovoltaic Output Prediction Using Gradient Boosting and Sky Imagery",
        "authors": ["Nikhil Rao", "Meera Iyer"],
        "institution": "Center for Renewable Energy Systems",
        "department": "Solar Forecasting Lab",
        "year": 2024,
        "subjects": ["Renewable Energy", "Artificial Intelligence"],
        "keywords": ["solar forecasting", "photovoltaic", "gradient boosting", "sky imagery", "cloud cover"],
        "abstract": "Short-term solar power forecasts stabilize grid dispatch. We combine ground sky-camera cloud features with numerical weather predictions in a gradient-boosted model for one-hour-ahead output forecasting.",
        "methodology": "Six months of five-minute power readings, sky-image cloud indices and weather forecasts were split chronologically. Features included lagged output, clear-sky normalisation and cloud motion vectors.",
        "findings": "Adding sky-imagery features reduced mean absolute error by 23 percent during partly cloudy conditions compared with weather features alone. Clear-sky accuracy was already high and changed little.",
        "limitations": "Camera lens soiling and night-time recalibration affect feature reliability; the model was trained at a single plant.",
        "conclusion": "Sky imagery meaningfully improves intraday forecasts under variable cloud conditions.",
    },
    {
        "key": "energy-02",
        "title": "Lifecycle Assessment of Second-Life Battery Storage for Campus Microgrids",
        "authors": ["Nikhil Rao", "Siddharth Rao"],
        "institution": "Center for Renewable Energy Systems",
        "department": "Energy Systems Analysis",
        "year": 2022,
        "subjects": ["Renewable Energy", "Materials Science"],
        "keywords": ["second-life batteries", "lifecycle assessment", "microgrid", "energy storage", "sustainability"],
        "abstract": "Repurposing electric-vehicle batteries for stationary storage may reduce waste and capital cost. We perform a lifecycle assessment comparing second-life packs with new lithium-iron-phosphate packs in a campus microgrid.",
        "methodology": "A functional unit of one megawatt-hour delivered over ten years was modelled with inventory data for transport, testing, replacement and end-of-life recycling. Sensitivity analysis varied round-trip efficiency and replacement rates.",
        "findings": "Second-life packs reduced embodied carbon by 31 percent in the base case. Higher replacement frequency erased most benefits when initial cell health was below 75 percent.",
        "limitations": "Inventory data for repurposing facilities are sparse and geographically specific.",
        "conclusion": "Second-life storage is environmentally favourable only when incoming pack health is screened rigorously.",
    },
    {
        "key": "edu-01",
        "title": "Learning Analytics for Early Identification of At-Risk Students",
        "authors": ["Anjali Kulkarni", "Arjun Bhat"],
        "institution": "Institute of Educational Technology",
        "department": "Learning Analytics Centre",
        "year": 2023,
        "subjects": ["Education", "Artificial Intelligence"],
        "keywords": ["learning analytics", "student retention", "early warning", "ethics", "interpretable models"],
        "abstract": "Early-warning systems can support student success when designed transparently. We evaluate interpretable models on engagement logs and discuss fairness and consent safeguards.",
        "methodology": "Anonymised engagement events from two academic years were aggregated weekly. Regularised logistic regression and a shallow tree model predicted course non-completion four weeks before the final assessment, with subgroup fairness checks.",
        "findings": "The interpretable logistic model reached 0.81 AUC with comparable calibration to the tree model. False-positive rates differed across entry cohorts, indicating a need for subgroup-specific thresholds.",
        "limitations": "Engagement logs measure platform activity rather than understanding, and missing data are not always random.",
        "conclusion": "Transparent models with fairness auditing are preferable to opaque risk scores in educational settings.",
    },
    {
        "key": "edu-02",
        "title": "Blended Inquiry-Based Learning in Undergraduate Research Methods Courses",
        "authors": ["Anjali Kulkarni", "Aisha Rahman"],
        "institution": "Institute of Educational Technology",
        "department": "Curriculum Research Group",
        "year": 2021,
        "subjects": ["Education"],
        "keywords": ["inquiry-based learning", "research methods", "undergraduate education", "blended learning", "assessment"],
        "abstract": "We report a quasi-experimental comparison of blended inquiry-based instruction against lecture-led delivery in an undergraduate research methods course.",
        "methodology": "Four sections across two semesters were assigned to inquiry-based or lecture-led formats. Concept inventories, research-proposal rubrics and reflection journals were analysed with baseline-adjusted comparisons.",
        "findings": "Students in inquiry-based sections scored 0.42 standard deviations higher on research-design rubrics. Developed critical-evaluation skills persisted in a follow-up assignment, though perceived workload increased.",
        "limitations": "Section assignment was not random and instructor effects cannot be fully separated from format effects.",
        "conclusion": "Structured inquiry activities improve research-design competence when scaffolding and workload are carefully managed.",
    },
    {
        "key": "mat-01",
        "title": "Mechanical and Thermal Behaviour of Bio-Based Composite Laminates",
        "authors": ["Devika Krishnan", "Rahul Verma"],
        "institution": "School of Materials Engineering",
        "department": "Composite Materials Laboratory",
        "year": 2022,
        "subjects": ["Materials Science"],
        "keywords": ["bio-based composites", "natural fibres", "laminates", "tensile strength", "thermal stability"],
        "abstract": "Natural-fibre reinforcements offer lower embodied energy than glass fibre. We characterise tensile, flexural and thermal properties of laminated bio-composites with varying fibre volume fractions.",
        "methodology": "Laminates with 20, 30 and 40 percent fibre volume fraction were fabricated by compression moulding and tested under ASTM tensile and flexural protocols. Thermogravimetric analysis assessed thermal stability.",
        "findings": "Flexural strength peaked at 30 percent fibre content and declined at 40 percent due to fibre agglomeration. Thermal stability improved modestly with fibre loading up to 30 percent.",
        "limitations": "Long-term moisture absorption and fatigue performance were outside the test programme.",
        "conclusion": "A 30 percent fibre fraction provides the best balance of mechanical performance and processability for the studied system.",
    },
    {
        "key": "mat-02",
        "title": "Graphite-Based Conductive Coatings for Low-Cost Environmental Sensors",
        "authors": ["Rahul Verma", "Nikhil Rao"],
        "institution": "School of Materials Engineering",
        "department": "Functional Coatings Group",
        "year": 2025,
        "subjects": ["Materials Science", "Information Systems"],
        "keywords": ["graphite coating", "conductive ink", "environmental sensor", "low-cost fabrication", "stability"],
        "abstract": "Conductive graphite coatings enable inexpensive sensing electrodes. We assess sheet resistance stability under humidity cycling and compare printability across three binder formulations.",
        "methodology": "Coatings were prepared with waterborne binders and screen-printed onto polymer substrates. Four-point probe measurements tracked sheet resistance across 500 hours of humidity cycling, and adhesion was tested by tape peel.",
        "findings": "The optimized binder maintained sheet resistance within 7 percent of baseline after humidity cycling and passed adhesion testing. The lowest-cost formulation cracked after 120 hours.",
        "limitations": "Long-term outdoor UV exposure and selectivity to specific analytes were not evaluated.",
        "conclusion": "Binder choice dominates the durability of printed graphite electrodes more than filler concentration.",
    },
]


def build_sample_pdf(record: dict, output_path: Path) -> list[dict]:
    """Generate a readable multi-page PDF from a sample record; returns page texts."""
    doc = pymupdf.open()
    sections = [
        ("Title and Metadata",
         f"{record['title']}\n\nAuthors: {', '.join(record['authors'])}\n"
         f"Institution: {record['institution']} - {record['department']}\n"
         f"Publication Year: {record['year']}\n"
         f"Subjects: {', '.join(record['subjects'])}\n"
         f"Keywords: {', '.join(record['keywords'])}\n\n"
         f"Note: Synthetic demonstration document created for ScholarSphere AI testing.\n"
         f"It is not a published paper and carries no DOI or ORCID.\n\n"
         f"Abstract\n{record['abstract']}"),
        ("Methodology and Findings",
         f"1. Introduction\n{record['abstract']}\n\n"
         f"2. Methodology\n{record['methodology']}\n\n"
         f"3. Findings\n{record['findings']}"),
        ("Limitations and Conclusion",
         f"4. Limitations\n{record['limitations']}\n\n"
         f"5. Conclusion\n{record['conclusion']}\n\n"
         f"References\nNo external references are included in this synthetic demonstration document."),
    ]
    page_texts = []
    for heading, body in sections:
        page = doc.new_page()
        text = f"{heading}\n\n{body}"
        page.insert_text((54, 60), heading, fontsize=14, fontname="hebo")
        # wrap lines to fit A4 width
        words = body.split()
        lines, current = [], ""
        for word in words:
            if len(current) + len(word) + 1 > 88:
                lines.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            lines.append(current)
        y = 92
        for line in lines:
            if y > 790:
                break
            page.insert_text((54, y), line, fontsize=10, fontname="helv")
            y += 14
        page_texts.append({"page": len(page_texts) + 1, "text": body})
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    doc.close()
    return page_texts

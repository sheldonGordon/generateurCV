from pathlib import Path

import pdfkit
import yaml
from jinja2 import Environment, FileSystemLoader

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
TEMPLATE_DIR = PROJECT_ROOT / "templates"
OUTPUT_DIR = PROJECT_ROOT / "output"
WKHTMLTOPDF = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"

PROFILES = {
    "LeadDev": "cv1_data.yaml",
    "DevJavaSenior": "cv2_data.yaml",
}

TEMPLATES = [
    "template.html",
    "template_ats.html",
    "template_moderne.html",
    "template_editorial.html",
    "template_compact.html",
]


def check_ats_readability(pdf_path: Path, expected_data: dict | None = None) -> None:
    """Vérifie automatiquement la lisibilité ATS du PDF et remonte les anomalies."""
    if PdfReader is None:
        print(f"Info : installez 'pypdf' (uv add pypdf) pour tester l'extraction ATS de {pdf_path.name}.")
        return

    reader = PdfReader(str(pdf_path))
    pages_text = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(pages_text).strip()

    errors: list[str] = []
    warnings: list[str] = []

    # 1. Vérifier que du texte est bien extractible (pas de PDF rendu en image)
    if len(full_text) < 200:
        errors.append("Texte extrait quasi vide : le PDF risque d'être illisible par un robot ATS.")

    # 2. Vérifier l'encodage des caractères accentués
    for bad_seq in ("Ã©", "Ã¨", "Ã ", "Ãª", "â€™", "\ufffd"):
        if bad_seq in full_text:
            errors.append(f"Problème d'encodage détecté dans le PDF ('{bad_seq}').")
            break

    # 3. Vérifier la présence des sections standard attendues par un ATS
    lower_text = full_text.lower()
    for section in ("expériences", "compétences", "formation"):
        if section not in lower_text:
            errors.append(f"Section standard manquante ou mal reconnue : '{section}'.")

    # 4. Vérifier que les données critiques du YAML sont bien présentes et non tronquées
    if expected_data:
        infos = expected_data.get("infos", {})
        contact = infos.get("contact", {})
        for label, value in (
            ("Nom", infos.get("nom")),
            ("Email", contact.get("email")),
            ("Téléphone", contact.get("telephone")),
        ):
            if value and value not in full_text:
                errors.append(f"{label} introuvable dans le texte extrait ({value}).")

    # 5. Vérifier le nombre de pages et les pages quasi vides
    if len(reader.pages) > 2:
        warnings.append(f"Le CV fait {len(reader.pages)} pages (2 pages max recommandées pour un ATS).")
    if len(reader.pages) > 1 and len(pages_text[-1].strip()) < 150:
        warnings.append("La dernière page contient très peu de texte (débordement léger à ajuster).")

    # Affichage du rapport
    print(f"\n--- Controle ATS : {pdf_path.name} ({len(reader.pages)} page(s)) ---")
    if not errors and not warnings:
        print("OK : Aucune anomalie ATS détectée.")
    else:
        for err in errors:
            print(f"[ERREUR ATS] {err}")
        for warn in warnings:
            print(f"[ALERTE ATS] {warn}")
    print("-" * 60)


def generate_cv(
    profiles: dict[str, str] | None = None,
    templates: list[str] | None = None,
    verify_ats: bool = True,
) -> list[Path]:
    profile_map = profiles if profiles is not None else PROFILES
    template_list = templates if templates is not None else TEMPLATES

    available_templates = [t for t in template_list if (TEMPLATE_DIR / t).is_file()]
    for missing in set(template_list) - set(available_templates):
        print(f"Attention : template introuvable, ignore -> {TEMPLATE_DIR / missing}")

    if not available_templates:
        raise FileNotFoundError(f"Aucun template HTML valide trouve dans {TEMPLATE_DIR}.")

    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF)
    options = {"encoding": "UTF-8"}

    generated_files: list[Path] = []
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for profile_label, yaml_filename in profile_map.items():
        data_file = DATA_DIR / yaml_filename
        if not data_file.is_file():
            print(f"Attention : fichier de donnees introuvable, ignore -> {data_file}")
            continue

        with data_file.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        base_name = data["infos"]["nom"].replace(" ", "_")

        for template_name in available_templates:
            template = env.get_template(template_name)
            html_out = template.render(cv=data)

            variant = Path(template_name).stem
            output_pdf = OUTPUT_DIR / f"CV_{base_name}_{profile_label}_{variant}.pdf"

            pdfkit.from_string(
                html_out,
                str(output_pdf),
                configuration=config,
                options=options,
            )
            generated_files.append(output_pdf)
            print(f"CV genere avec succes : {output_pdf}")

            if verify_ats and "ats" in variant.lower():
                check_ats_readability(output_pdf)

    return generated_files


def main() -> None:
    generate_cv()


if __name__ == "__main__":
    main()
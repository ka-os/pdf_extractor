print("Executing updated script...\n")
import argparse
import re
import csv
import os
from datetime import datetime
from pprint import pformat
# NOTE: This script requires the 'pdfplumber' library.
# Install it using: pip install pdfplumber

try:
    import pdfplumber
except ImportError:
    print("Error: 'pdfplumber' library not found.")
    print("Please install it using: pip install pdfplumber")
    exit(1)

# --- Configuration for Entity Extraction (Simplified Regex for 'Tiny Project') ---

ENTITY_PATTERNS = {
    # Simple patterns for common entities
    "email_addresses": r'[\w\.-]+@[\w\.-]+',
    "dates": r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4}\b',
    # Currency values (covers $XX.XX, €XX, £XX, CAD/USD)
    "currency_values": r'(\$|£|€)\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\b|\b(USD|CAD|EUR)\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\b',
}

# --- Core Extraction Functions ---

def get_metadata(pdf):
    """Extracts fundamental metadata from the PDF document."""
    metadata = pdf.metadata
    
    def clean_date(date_str):
        if date_str and date_str.startswith('D:'):
            date_str = date_str[2:16]
            try:
                return datetime.strptime(date_str, '%Y%m%d%H%M%S').strftime('%Y-%m-%d %H:%M:%S')
            except ValueError:
                pass
        return metadata.get(key)
    
    for key in ['CreationDate', 'ModDate']:
        if key in metadata:
            metadata[key] = clean_date(metadata[key])

    metadata['TotalPages'] = len(pdf.pages)
    metadata['FileSize_Bytes'] = os.path.getsize(pdf.stream.name) if hasattr(pdf.stream, 'name') else 'N/A'
    metadata['Extractor_Timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    return metadata

def extract_entities(text: str) -> dict:
    """Uses regex patterns to find specific entities in the text."""
    extracted = {}
    for key, pattern in ENTITY_PATTERNS.items():
        matches = set(re.findall(pattern, text, re.IGNORECASE))
        
        if key == "currency_values":
            cleaned_matches = set()
            for match in matches:
                cleaned_match = "".join(filter(None, match))
                if cleaned_match:
                    cleaned_matches.add(cleaned_match)
            extracted[key] = list(cleaned_matches)
        else:
            extracted[key] = list(matches)
    
    return extracted

def extract_tables(pdf) -> list:
    """Extracts tables from all pages of the PDF."""
    all_tables = []
    for i, page in enumerate(pdf.pages):
        page_tables = page.extract_tables()
        if page_tables:
            for table_data in page_tables:
                all_tables.append({
                    "page": i + 1,
                    "row_count": len(table_data),
                    "header": table_data[0] if table_data else None,
                    "data": table_data
                })
    return all_tables

def process_pdf(pdf_path: str, simple_content: bool = False):
    """Main function to open, process, and extract content from the PDF."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            full_text = "".join(page.extract_text() for page in pdf.pages if page.extract_text())
            
            if simple_content:
                entities = extract_entities(full_text)
                return {
                    "raw_text": full_text,
                    "extracted_entities": entities
                }

            metadata = get_metadata(pdf)
            tables = extract_tables(pdf)
            entities = extract_entities(full_text)
            
            extracted_data = {
                "raw_text_length": len(full_text),
                "extracted_entities": entities,
                "extracted_tables": tables
            }

            return metadata, extracted_data

    except FileNotFoundError:
        print(f"\nError: File not found at path: {pdf_path}")
        return None, None
    except Exception as e:
        print(f"\nAn error occurred while processing the PDF: {e}")
        return None, None

def write_simple_txt(output_path: str, data: dict):
    """Writes simple text and entities to a TXT file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("--- EXTRACTED ENTITIES ---\n")
        for key, values in data['extracted_entities'].items():
            f.write(f"\n{key.replace('_', ' ').upper()}:\n")
            if values:
                f.write("  - " + "\n  - ".join(values) + "\n")
            else:
                f.write("  - None found.\n")
        f.write("\n--- RAW TEXT ---\n")
        f.write(data['raw_text'])
    print(f"✅ Simple text report saved to: {output_path}")

def write_simple_csv(output_path: str, data: dict):
    """Writes extracted entities to a simple CSV file."""
    with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Entity Type", "Value"])
        for entity_type, values in data['extracted_entities'].items():
            for value in values:
                writer.writerow([entity_type.upper(), value])
    print(f"✅ Simple CSV report saved to: {output_path}")

def write_full_txt_report(output_path: str, metadata: dict, data: dict):
    """Writes the full extraction report to a readable plain text file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("#" * 50 + "\n")
        f.write("### PDF Content Extraction Report (TXT) ###\n")
        f.write(f"### Generated on: {metadata.get('Extractor_Timestamp')}\n")
        f.write("#" * 50 + "\n\n")

        f.write("=" * 15 + " PDF METADATA " + "=" * 15 + "\n")
        for key, value in metadata.items():
            f.write(f"{key}: {pformat(value)}\n")
        f.write("=" * 44 + "\n\n")

        f.write("=" * 10 + " EXTRACTED CONTENT DATA " + "=" * 10 + "\n")
        
        f.write("\n--- 1. SPECIFIC ENTITIES ---\n")
        for key, values in data['extracted_entities'].items():
            f.write(f"\n{key.replace('_', ' ').upper()} ({len(values)} found):\n")
            if values:
                f.write("  - " + "\n  - ".join(values) + "\n")
            else:
                f.write("  - None found.\n")

        f.write("\n--- 2. TABLES ---\n")
        if data['extracted_tables']:
            for table_info in data['extracted_tables']:
                f.write(f"\nPage {table_info['page']} ({table_info['row_count']} rows):\n")
                
                if table_info['data']:
                    cleaned_data = []
                    for row in table_info['data']:
                        cleaned_row = [str(cell).replace('\n', ' ') if cell is not None else '' for cell in row]
                        cleaned_data.append(cleaned_row)
                    
                    if not cleaned_data:
                        continue

                    col_widths = [max(len(cell) for cell in col) for col in zip(*cleaned_data)]
                    
                    header = cleaned_data[0]
                    f.write("    " + " | ".join(header[i].ljust(col_widths[i]) for i in range(len(header))) + "\n")
                    f.write("    " + "-+-".join("-" * width for width in col_widths) + "\n")
                    
                    for row in cleaned_data[1:]:
                        f.write("    " + " | ".join(row[i].ljust(col_widths[i]) for i in range(len(row))) + "\n")
        else:
            f.write("No tables extracted.\n")
        
        f.write("\n" + "=" * 44 + "\n")
    print(f"✅ Report saved to: {output_path}")

def write_full_csv_report(output_path: str, metadata: dict, data: dict):
    """Writes the extracted entities and tables to a structured CSV file."""
    with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)

        writer.writerow(["Data Category", "Subcategory/Key", "Value"])
        for key, value in metadata.items():
            writer.writerow(['METADATA', key, str(value)])
        for entity_type, values in data['extracted_entities'].items():
            for value in values:
                writer.writerow(['ENTITY', entity_type.upper(), value])

        if data['extracted_tables']:
            writer.writerow([])
            writer.writerow(['TABLES'])

            for table in data['extracted_tables']:
                writer.writerow([f"TABLE, Page {table['page']}"])
                
                cleaned_data = []
                for row in table['data']:
                    cleaned_row = [str(cell).replace('\n', ' ') if cell is not None else '' for cell in row]
                    cleaned_data.append(cleaned_row)
                
                if cleaned_data:
                    writer.writerows(cleaned_data)
                
                writer.writerow([])
    
    print(f"✅ Structured data saved to: {output_path}")


def main():
    """Sets up the CLI argument parser and executes the extraction workflow."""
    parser = argparse.ArgumentParser(
        description="A Python CLI tool to extract content from a PDF file.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'pdf_file',
        nargs='?',
        default=None,
        type=str,
        help="The path to the PDF file you wish to process."
    )
    parser.add_argument(
        '-o', '--output-format',
        type=str,
        choices=['csv', 'txt'],
        help="Output format. If specified, creates an output file with a timestamp (e.g., my_doc_2025-11-01-15-30.txt)."
    )
    parser.add_argument(
        '-s', '--simple-content',
        action='store_true',
        help="Extract simple text content, ignoring tables and structure."
    )
    
    args = parser.parse_args()

    if not args.pdf_file:
        parser.print_help()
        return

    pdf_path = args.pdf_file
    base_name = os.path.splitext(os.path.basename(pdf_path))[0]
    timestamp = datetime.now().strftime('%Y-%m-%d-%H-%M')

    print(f"--- Starting extraction for: {pdf_path} ---")

    if args.simple_content:
        simple_data = process_pdf(pdf_path, simple_content=True)
        if simple_data:
            if args.output_format:
                output_filename = f"{base_name}_{timestamp}.{args.output_format}"
                if args.output_format == 'txt':
                    write_simple_txt(output_filename, simple_data)
                elif args.output_format == 'csv':
                    write_simple_csv(output_filename, simple_data)
            else:
                # Print to console if no output format is specified
                print("\n--- SIMPLE EXTRACTION (CONSOLE) ---\n")
                print(pformat(simple_data))
    else:
        metadata, extracted_data = process_pdf(pdf_path)
        if metadata and extracted_data:
            if args.output_format:
                output_filename = f"{base_name}_{timestamp}.{args.output_format}"
                if args.output_format == 'txt':
                    write_full_txt_report(output_filename, metadata, extracted_data)
                elif args.output_format == 'csv':
                    write_full_csv_report(output_filename, metadata, extracted_data)
            else:
                # Print to console if no output format is specified
                print("\n--- FULL EXTRACTION (CONSOLE) ---\n")
                print("--- METADATA ---")
                print(pformat(metadata))
                print("\n--- EXTRACTED DATA ---")
                print(pformat(extracted_data))

    print("\n--- Extraction Complete ---")


if __name__ == "__main__":
    main()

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

# NOTE ON COMPLEX EXTRACTION:
# For reliable 'people names', 'company addresses', and complex 'currency values'
# in a production setting, you would need advanced NLP libraries like spaCy
# or specialized parsing tools, as simple regex is often too brittle.

# --- Core Extraction Functions ---

def get_metadata(pdf):
    """Extracts fundamental metadata from the PDF document."""
    metadata = pdf.metadata
    
    # Clean up dates for better readability
    def clean_date(date_str):
        if date_str and date_str.startswith('D:'):
            # Format is typically D:YYYYMMDDHHMMSS[+/-]offset
            date_str = date_str[2:16]
            try:
                # Attempt to parse common format
                return datetime.strptime(date_str, '%Y%m%d%H%M%S').strftime('%Y-%m-%d %H:%M:%S')
            except ValueError:
                pass
        return metadata.get(key)
    
    for key in ['CreationDate', 'ModDate']:
        if key in metadata:
            metadata[key] = clean_date(metadata[key])

    # Add useful general stats
    metadata['TotalPages'] = len(pdf.pages)
    metadata['FileSize_Bytes'] = os.path.getsize(pdf.stream.name) if hasattr(pdf.stream, 'name') else 'N/A'
    metadata['Extractor_Timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    return metadata

def extract_entities(text: str) -> dict:
    """Uses regex patterns to find specific entities in the text."""
    extracted = {}
    for key, pattern in ENTITY_PATTERNS.items():
        # Find all unique matches
        matches = set(re.findall(pattern, text, re.IGNORECASE))
        
        # Handle complex currency matches (which return tuples)
        if key == "currency_values":
            cleaned_matches = set()
            for match in matches:
                # Filter out empty strings in the tuple and join remaining parts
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
        # Use default table settings
        page_tables = page.extract_tables()
        if page_tables:
            for table_data in page_tables:
                all_tables.append({
                    "page": i + 1,
                    "row_count": len(table_data),
                    "header": table_data[0] if table_data else None,
                    "data": table_data # Store the full list of lists
                })
    return all_tables

def process_pdf(pdf_path: str):
    """Main function to open, process, and extract all content from the PDF."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            # 1. Extract Metadata
            metadata = get_metadata(pdf)

            # 2. Extract All Raw Text
            full_text = "".join(page.extract_text() for page in pdf.pages if page.extract_text())
            
            # 3. Extract Tables
            tables = extract_tables(pdf)

            # 4. Extract Specific Entities from Raw Text
            entities = extract_entities(full_text)
            
            # 5. Combine extracted data with raw text/tables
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

def write_txt_file(output_path: str, metadata: dict, data: dict):
    """Writes the extracted data to a readable plain text file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("#" * 50 + "\n")
        f.write("### PDF Content Extraction Report (TXT) ###\n")
        f.write(f"### Generated on: {metadata.get('Extractor_Timestamp')}\n")
        f.write("#" * 50 + "\n\n")

        # PART 1: METADATA
        f.write("=" * 15 + " PDF METADATA " + "=" * 15 + "\n")
        for key, value in metadata.items():
            # Use pformat for complex values like lists/dicts
            f.write(f"{key}: {pformat(value)}\n")
        f.write("=" * 44 + "\n\n")

        # PART 2: EXTRACTED CONTENT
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
                
                # To make tables readable, calculate max column widths
                if table_info['data']:
                    # Clean up data: replace None and newline characters
                    cleaned_data = []
                    for row in table_info['data']:
                        cleaned_row = [str(cell).replace('\n', ' ') if cell is not None else '' for cell in row]
                        cleaned_data.append(cleaned_row)
                    
                    # Determine column widths
                    col_widths = [max(len(cell) for cell in col) for col in zip(*cleaned_data)]
                    
                    # Write header and separator
                    header = cleaned_data[0]
                    f.write("    " + " | ".join(header[i].ljust(col_widths[i]) for i in range(len(header))) + "\n")
                    f.write("    " + "-+-".join("-" * width for width in col_widths) + "\n")
                    
                    # Write table rows
                    for row in cleaned_data[1:]:
                        f.write("    " + " | ".join(row[i].ljust(col_widths[i]) for i in range(len(row))) + "\n")
        else:
            f.write("No tables extracted.\n")
        
        f.write("\n" + "=" * 44 + "\n")
    print(f"✅ Report saved to: {output_path}")

def write_csv_file(output_path: str, metadata: dict, data: dict):
    """Writes the extracted entities and tables to a structured CSV file."""
    
    # Open the file and start writing
    with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)

        # 1. Write Metadata and Entities first
        writer.writerow(["Data Category", "Subcategory/Key", "Value"])
        for key, value in metadata.items():
            writer.writerow(['METADATA', key, str(value)])
        for entity_type, values in data['extracted_entities'].items():
            for value in values:
                writer.writerow(['ENTITY', entity_type.upper(), value])

        # 2. Write a separator and then the tables
        if data['extracted_tables']:
            writer.writerow([]) # Add a blank line for separation
            writer.writerow(['TABLES']) # Main header for the tables section

            for table in data['extracted_tables']:
                # Add a header for each table
                writer.writerow([f"TABLE, Page {table['page']}"])
                
                # Clean the table data (remove newlines, handle None)
                cleaned_data = []
                for row in table['data']:
                    cleaned_row = [str(cell).replace('\n', ' ') if cell is not None else '' for cell in row]
                    cleaned_data.append(cleaned_row)
                
                # Write the cleaned table data row by row
                if cleaned_data:
                    writer.writerows(cleaned_data)
                
                writer.writerow([]) # Add a blank line after each table
    
    print(f"✅ Structured data saved to: {output_path}")


def main():
    """Sets up the CLI argument parser and executes the extraction workflow."""
    parser = argparse.ArgumentParser(
        description="A Python CLI tool to extract metadata and structured content (text, tables, entities) from a PDF file.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'pdf_file',
        type=str,
        help="The path to the PDF file you wish to process."
    )
    
    # Optional arguments for output naming
    parser.add_argument(
        '-o', '--output_name',
        type=str,
        default='extracted_report',
        help="Base name for the output files (e.g., 'report' creates report.txt and report.csv)."
    )
    
    args = parser.parse_args()
    pdf_path = args.pdf_file
    base_name = args.output_name

    print(f"--- Starting extraction for: {pdf_path} ---")

    metadata, extracted_data = process_pdf(pdf_path)

    if metadata and extracted_data:
        # Define output file paths
        txt_output = f"{base_name}.txt"
        csv_output = f"{base_name}.csv"
        
        # Write files as required
        write_txt_file(txt_output, metadata, extracted_data)
        write_csv_file(csv_output, metadata, extracted_data)
        
        print("\n--- Extraction Complete ---")
        print(f"Run example: python {os.path.basename(__file__)} my_document.pdf")


if __name__ == "__main__":
    main()

#EOF v2
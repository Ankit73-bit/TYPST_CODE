import asyncio
import os
import logging
import ray
import typst
from TemplateManager import TemplateManager, replace_placeholders
from PyPDF2 import PdfReader, PdfWriter

@ray.remote
def create_typ_file(record, template_content, output_dir, state, template_name):
    prospect_no = next(iter(record.values()), None)
    
    if not prospect_no:
        logging.warning(f"No valid data found for creating filename in record: {record}")
        return None

    try:
        if template_name == 'default.typ':
            logging.warning(f"Template for state '{state}' not found. Using 'default.typ' for {prospect_no}.")

        modified_typ_content = replace_placeholders.remote(template_content, record)
        output_typ_file = os.path.join(output_dir, f'{prospect_no}.typ')
        os.makedirs(os.path.dirname(output_typ_file), exist_ok=True)
        
        with open(output_typ_file, 'w', encoding='utf-8') as file:
            file.write(ray.get(modified_typ_content))      
            
        return output_typ_file
    except Exception as e:
        logging.error(f"Error creating .typ file for {prospect_no}: {e}")

        return None
    

def remove_pdf_password(input_pdf_path):
    """Remove password protection from a PDF."""
    output_pdf_path = input_pdf_path.replace('.pdf', '_decrypted.pdf')
    try:
        reader = PdfReader(input_pdf_path)
        writer = PdfWriter()

        # Copy all pages from the input file
        for page in reader.pages:
            writer.add_page(page)
        
        # Save the decrypted PDF
        with open(output_pdf_path, "wb") as output_pdf_file:
            writer.write(output_pdf_file)

        # Replace the encrypted PDF with the decrypted one
        os.remove(input_pdf_path)
        os.rename(output_pdf_path, input_pdf_path)

    except Exception as e:
        logging.error(f"Error removing password from {input_pdf_path}: {e}")


def apply_pdf_password_protection(pdf_file_path, password):
    """Apply password protection to the generated PDF file."""
    output_pdf_path = pdf_file_path.replace('.pdf', '_protected.pdf')
    try:
        reader = PdfReader(pdf_file_path)
        writer = PdfWriter()
        
        for page in reader.pages:
            writer.add_page(page)
        
        # Set password
        writer.encrypt(password)
        
        # Save the password-protected PDF
        with open(output_pdf_path, "wb") as output_pdf_file:
            writer.write(output_pdf_file)
        
        # Replace the unprotected PDF with the protected one
        os.remove(pdf_file_path)
        os.rename(output_pdf_path, pdf_file_path)
        
    except Exception as e:
        logging.error(f"Error applying password protection to {pdf_file_path}: {e}")

@ray.remote
def convert_typ_to_pdf(typ_file, output_dir, password):
    pdf_file_name = os.path.basename(typ_file).replace('.typ', '.pdf')
    pdf_file_path = os.path.join(output_dir, pdf_file_name)
    
    try:
        # Compile the .typ file to PDF
        typst.compile(typ_file, output=pdf_file_path)
        
        # Apply password protection with default password if none is provided
        if password:
            apply_pdf_password_protection(pdf_file_path, password)
        else:
            default_password = "password"  # You can change this
            logging.warning(f"No password provided for {typ_file}. Applying default password.")
            apply_pdf_password_protection(pdf_file_path, default_password)

        # Remove the original .typ file after conversion
        os.remove(typ_file)
    except Exception as e:
        logging.error(f"Error converting {typ_file} to PDF: {e}")


@ray.remote
def convert_typ_to_pdf_unprotected(typ_file, output_dir):
    pdf_file_name = os.path.basename(typ_file).replace('.typ', '.pdf')
    pdf_file_path = os.path.join(output_dir, pdf_file_name)
    try:
        typst.compile(typ_file, output=pdf_file_path)
        os.remove(typ_file)
    except Exception as e:
        logging.error(f"Error converting {typ_file} to PDF: {e}")


class PDFFileProcessor:
    def __init__(self, template_dir, is_disabled, is_enabled, is_paused, is_stopped, update_status_callback=None):
        self.current_batch = 0
        self.is_disabled = is_disabled
        self.is_enabled = is_enabled
        self.is_paused = is_paused  # Asyncio Event for pausing
        self.is_stopped = is_stopped  # Asyncio Event for stopping
        self.update_status_callback = update_status_callback
        self.template_manager = TemplateManager(template_dir)

    async def process_files_in_batches(self, data_list, output_dir, templates, batch_size=500):
        """Process files in batches and convert them to PDF."""
        total_records = len(data_list)
        total_batches = (total_records + batch_size - 1) // batch_size

        self.current_batch = 0  # Reset current_batch for a new run

        while self.current_batch < total_batches:
            if self.is_stopped.is_set():
                logging.info(f"Processing stopped at batch {self.current_batch + 1} of {total_batches}.")
                if self.update_status_callback:
                    self.update_status_callback("Status: Processing stopped.")
                break

            if self.is_paused.is_set():
                logging.info(f"Processing paused after batch {self.current_batch}.")
                if self.update_status_callback:
                    self.update_status_callback(f"Status: Paused at batch {self.current_batch}.")
                await self.wait_until_resumed()
                continue

            start_idx = self.current_batch * batch_size
            end_idx = min(start_idx + batch_size, total_records)
            batch_records = data_list[start_idx:end_idx]

            logging.info(f"Processing batch {self.current_batch + 1} of {total_batches}...")

            try:
                create_tasks = [
                    create_typ_file.remote(
                        record, 
                        templates.get(self.template_manager.template_dict.get(record.get('State', '').strip().upper(), 'DEFAULT'), templates['default.typ']), 
                        output_dir, 
                        record.get('State', '').strip().upper(), 
                        self.template_manager.template_dict.get(record.get('State', '').strip().upper(), 'DEFAULT')
                    ) for record in batch_records
                ]
                
                typ_files = await asyncio.gather(*create_tasks)
                typ_files = [f for f in typ_files if f]  # Filter out None values (failed tasks)

                if typ_files:
                    logging.info(f"Converting {len(typ_files)} .typ files to PDFs...")
                    if self.is_enabled:
                        convert_tasks = [
                            convert_typ_to_pdf.remote(typ_file, output_dir, record.get('password'))
                            for typ_file, record in zip(typ_files, batch_records)
                        ]
                    else:  # If unprotected mode is selected
                        convert_tasks = [convert_typ_to_pdf_unprotected.remote(typ_file, output_dir) for typ_file in typ_files]
                    await asyncio.gather(*convert_tasks)

                logging.info(f"Batch {self.current_batch + 1} complete.")
            except Exception as e:
                logging.error(f"Error processing batch {self.current_batch + 1}: {e}")

            self.current_batch += 1
            await asyncio.sleep(3)  # Prevent overwhelming the system

        if self.current_batch == total_batches:
            logging.info("All batches processed successfully.")
            if self.update_status_callback:
                self.update_status_callback("Status: All batches processed successfully.")
    

    async def wait_until_resumed(self):
        """Wait until the processing is resumed or stopped."""
        while self.is_paused.is_set() and not self.is_stopped.is_set():
            await asyncio.sleep(1)


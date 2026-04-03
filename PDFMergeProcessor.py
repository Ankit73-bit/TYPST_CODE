import os
import logging
import asyncio
import gc
from PyPDF2 import PdfMerger
import ray
import typst
from TemplateManager import TemplateManager, replace_placeholders


@ray.remote
def merge_create_typ_file(record, template_content, output_dir):
    prospect_no = next(iter(record.values()), None)
    
    if not prospect_no:
        logging.warning(f"No valid data found for creating filename in record: {record}")
        return None

    try:
        modified_typ_content = ray.get(replace_placeholders.remote(template_content, record))
        output_typ_file = os.path.join(output_dir, f'{prospect_no}.typ')
        os.makedirs(os.path.dirname(output_typ_file), exist_ok=True)
        
        with open(output_typ_file, 'w', encoding='utf-8') as file:
            file.write(modified_typ_content)
            
        return output_typ_file
    except Exception as e:
        logging.error(f"Error creating .typ file for {prospect_no}: {e}")
        return None


@ray.remote
def merge_convert_typ_to_pdf(typ_file, output_dir):
    pdf_file_path = os.path.join(output_dir, os.path.basename(typ_file).replace('.typ', '.pdf'))
    try:
        typst.compile(typ_file, output=pdf_file_path)
        return pdf_file_path
    except Exception as e:
        logging.error(f"Error converting {typ_file} to PDF: {e}")
        return None


def merge_pdfs(pdf_files, output_dir, batch_num):
    merger = PdfMerger()
    for pdf_file in pdf_files:
        merger.append(pdf_file)
    merged_pdf_path = os.path.join(output_dir, f'merged_batch_{batch_num}.pdf')
    merger.write(merged_pdf_path)
    merger.close()
    logging.info(f"Created merged PDF file: {merged_pdf_path}")


class PDFMergeProcessor:
    def __init__(self, template_dir, is_paused, is_stopped, update_status_callback=None):
        self.template_manager = TemplateManager(template_dir)
        self.is_paused = is_paused
        self.is_stopped = is_stopped
        self.update_status_callback = update_status_callback

    async def process_merge_files_in_batches(self, data_list, output_dir, templates, pdf_batch_size=500, merge_batch_size=1000):
        total_records = len(data_list)
        total_batches = (total_records + pdf_batch_size - 1) // pdf_batch_size
        self.current_batch = 0
        pdf_files = []

        for i in range(0, total_records, pdf_batch_size):
            if self.is_stopped.is_set():
                logging.info(f"Processing stopped at batch {self.current_batch + 1} of {total_batches}.")
                if self.update_status_callback:
                    self.update_status_callback("Status: Processing stopped.")
                return

            while self.is_paused.is_set():
                logging.info(f"Processing paused at batch {self.current_batch + 1}.")
                self.update_status(f"Paused at batch {self.current_batch + 1}.")
                await self.wait_until_resumed()

            batch_records = data_list[i:i + pdf_batch_size]
            logging.info(f"Processing batch {self.current_batch + 1} of {total_batches}...")

            create_tasks = [
                merge_create_typ_file.remote(
                    record,
                    templates.get(self.template_manager.template_dict.get(record.get('State', '').strip().upper(), 'DEFAULT'), templates.get('default.typ')),
                    output_dir
                ) for record in batch_records
            ]

            typ_files = await asyncio.gather(*create_tasks)
            typ_files = [f for f in typ_files if f]

            if typ_files:
                logging.info(f"Converting {len(typ_files)} .typ files to PDFs...")
                convert_tasks = [merge_convert_typ_to_pdf.remote(typ_file, output_dir) for typ_file in typ_files]
                batch_pdf_files = await asyncio.gather(*convert_tasks)
                batch_pdf_files = [f for f in batch_pdf_files if f]
                pdf_files.extend(batch_pdf_files)

                # Remove .typ files after conversion
                self.remove_files(typ_files)

                if len(pdf_files) >= merge_batch_size:
                    merge_batch_num = (self.current_batch + 1) // (merge_batch_size // pdf_batch_size)
                    merge_pdfs(pdf_files[:merge_batch_size], output_dir, merge_batch_num)
                    self.remove_files(pdf_files[:merge_batch_size])
                    pdf_files = pdf_files[merge_batch_size:]

            logging.info(f"Batch {self.current_batch + 1} complete.")
            self.current_batch += 1
            await asyncio.sleep(3)

        # Merge any remaining PDFs
        if pdf_files:
            merge_batch_num = (self.current_batch + 1) // (merge_batch_size // pdf_batch_size)
            merge_pdfs(pdf_files, output_dir, merge_batch_num)
            self.remove_files(pdf_files)


    async def wait_until_resumed(self):
        """Wait until the processing is resumed or stopped."""
        while self.is_paused.is_set() and not self.is_stopped.is_set():
            await asyncio.sleep(1)

    def remove_files(self, file_list):
        """Remove specified files and collect garbage."""
        for file in file_list:
            os.remove(file)
        gc.collect()
        logging.info("Removed specified files and collected garbage.")

    def update_status(self, message):
        if self.update_status_callback:
            self.update_status_callback(f"Status: {message}")

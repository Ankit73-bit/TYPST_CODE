import os
import logging
import pandas as pd
import ray


class TemplateManager:
    def __init__(self, template_dir):
        self.template_dir = template_dir
        self.template_dict = {
            'BIHAR': 'hindi.typ', 'DELHI': 'hindi.typ', 'HARYANA': 'hindi.typ', 'JHARKHAND': 'hindi.typ', 
            'HIMACHAL PRADESH': 'hindi.typ', 'MADHYA PRADESH': 'hindi.typ', 'RAJASTHAN': 'hindi.typ', 
            'CHHATTISGARH': 'hindi.typ', 'UTTAR PRADESH': 'hindi.typ', 'UTTARAKHAND': 'hindi.typ', 'CHANDIGARH': "hindi.typ",
            'JAMMU & KASHMIR': "hindi.typ",
            'WEST BENGAL': 'bengali.typ', 'TRIPURA': 'bengali.typ',
            'ASSAM': 'assamese.typ',
            'GUJARAT': 'gujarati.typ',
            'KARNATAKA': 'kannada.typ',
            'GOA': 'marathi.typ', 'MAHARASHTRA': 'marathi.typ',
            'ORISSA': 'orisa.typ',
            'PUNJAB': 'punjabi.typ',
            'TAMIL NADU': 'tamil.typ',
            'ANDHRA PRADESH': 'telugu.typ',
            'TELANGANA': 'telugu.typ',
            'KERALA': 'malayalam.typ',
            "KANNADA": "kannada.typ",
            "TELUGU": "telugu.typ",
            "MARATHI": "marathi.typ",
            'DEFAULT': 'default.typ',
            '': 'default.typ',
            '-': 'default.typ',
        }
        self.template_dict = {key.upper(): value for key, value in self.template_dict.items()}
        self.templates = self.load_templates()

    # Load data from Excel file
    def load_data(self, file_path):
        df = pd.read_excel(file_path)
        return df.to_dict(orient='records')

    # Load templates from files
    def load_templates(self):
        templates = {}
        default_template_path = os.path.join(self.template_dir, self.template_dict['DEFAULT'])

        if not os.path.isfile(default_template_path):
            raise FileNotFoundError(f"Default template file '{default_template_path}' does not exist.")

        with open(default_template_path, 'r', encoding='utf-8') as file:
            default_template_content = file.read()

        for state, template_name in self.template_dict.items():
            template_path = os.path.join(self.template_dir, template_name)
            if os.path.isfile(template_path):
                with open(template_path, 'r', encoding='utf-8') as file:
                    templates[template_name] = file.read()
                logging.info(f"Loaded template for {state}: {template_name}")
            else:
                templates[template_name] = default_template_content
                if state != 'DEFAULT':
                    logging.warning(f"Template for state '{state}' not found. Using default template '{self.template_dict['DEFAULT']}' instead.")

        return templates


# Ray task to replace placeholders
@ray.remote
def replace_placeholders(typ_file_content, data):
    for key, value in data.items():
        # Handle None, NaN, empty strings, or "nan" as string
        if value is None or pd.isna(value) or str(value).strip().lower() == "nan":
            clean_value = ''
        else:
            clean_value = str(value).strip()

        placeholder = f'{{{{{key}}}}}'  # e.g., {{NAME}}
        typ_file_content = typ_file_content.replace(placeholder, clean_value)
    return typ_file_content


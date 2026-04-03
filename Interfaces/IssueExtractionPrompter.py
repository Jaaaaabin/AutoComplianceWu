import os 
import json
import time
from datetime import datetime
from openai import OpenAI

from config import LLMConfig
project_config = LLMConfig()

class IssueExtractionPrompter:
    
    def __init__(self, api_key, model, system_prompt, base_url=None, use_advanced_params=True):
        """
        Base class for issue extraction prompt execution.
        :param api_key: API key for the model provider.
        :param model: Model name.
        :param system_prompt: System-level prompt configuration.
        :param base_url: (Optional) Base URL for non-OpenAI providers.
        :param use_advanced_params: Determines whether to use additional parameters (specific to OpenAI).
        """
        self.client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
        self.model = model
        self.system_prompt = system_prompt
        self.use_advanced_params = use_advanced_params
        self.execution_results = []

    def execute_prompter(self, prompt):
        """Executes the prompt and returns the response."""
        try:
            request_params = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 256,
            }
            
            if self.use_advanced_params:
                request_params.update({"temperature": 0, "top_p": 1})
            
            start_time = time.time()
            response = self.client.chat.completions.create(**request_params)
            elapsed_time = time.time() - start_time
            result_content = response.choices[0].message.content
            
            # Log results
            self.execution_results.append({
                "prompt": prompt,
                "response": result_content,
                "time_taken": elapsed_time,
                "model": self.model
            })

            # Export results to JSON with real time.
            self.export_results_to_json_realtime()

            return result_content

        except Exception as e:
            
            print(f"Error: {str(e)}")
            return None

    def export_results_to_json_realtime(self):
        """Exports stored execution results to a JSON file named with the current date."""
        try:
            folder = "tempo_resources/res_prompt"
            os.makedirs(folder, exist_ok=True)
            filename = os.path.join(folder, f"{self.model}_{datetime.now().strftime('%m-%d-%H-%M-%S')}.json")
            
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(self.execution_results, f, ensure_ascii=False, indent=4)
            
        except Exception as e:
            print(f"Error exporting results: {e}")

# Specialized classes inheriting from the base class
class IssueExtractionPrompterChatGPT(IssueExtractionPrompter):
    def __init__(
        self,
        prompt_text_type,
        model_type=''):
        
        if model_type == '':
            
            model_type = project_config.OPENAI_MODEL
            # model_type = project_config.OPENROUTER_MODEL
        
        super().__init__(

            api_key=project_config.OPENAI_API_KEY,
            # api_key=project_config.OPENROUTER_API_KEY,
            # base_url="https://openrouter.ai/api/v1",
            model=model_type,
            system_prompt=project_config.PROMPTS[prompt_text_type],
            use_advanced_params=True # OpenAI supports these parameters.
        )

class IssueExtractionPrompterDeepSeek(IssueExtractionPrompter):
    def __init__(
        self,
        prompt_text_type,
        model_type=''):
        
        if model_type == '':
            model_type = project_config.OPENAI_MODEL

        super().__init__(
            api_key=project_config.DEEPSEEK_API_KEY,
            model=model_type,
            system_prompt=project_config.PROMPTS[prompt_text_type],
            base_url=project_config.DEEPSEEK_BASE_URL,
            use_advanced_params=False # DeepSeek does not support these parameters.
        )

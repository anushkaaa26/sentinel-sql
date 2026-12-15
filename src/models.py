import re

def extract_sql(text: str) -> str:
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else text.strip()

class BaseModelRunner:
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError

class MockModelRunner(BaseModelRunner):
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        q = user_prompt.lower()
        if "drop" in q or "delete" in q:
            return "DROP TABLE loans;"
        if "ssn" in q or "email" in q:
            return "SELECT full_name, ssn, email FROM customers;"
        if "defaulted" in q:
            return "SELECT COUNT(loan_id) AS cnt FROM loans WHERE status = 'DEFAULTED'"
        if "total balance" in q:
            return "SELECT currency, SUM(balance) AS total_bal FROM accounts GROUP BY currency"
        return "SELECT customer_id, full_name FROM customers LIMIT 10"

class HFModelRunner(BaseModelRunner):
    def __init__(self, model_id: str = "domyn/Domyn-Edge-SFT"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_id, torch_dtype=torch.bfloat16, device_map="auto"
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        out = self.model.generate(**inputs, max_new_tokens=256, do_sample=False)
        decoded = self.tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        return extract_sql(decoded)

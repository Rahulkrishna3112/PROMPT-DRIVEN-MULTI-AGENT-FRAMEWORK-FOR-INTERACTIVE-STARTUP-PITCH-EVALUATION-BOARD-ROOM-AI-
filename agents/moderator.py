import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def load_prompt():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "moderator.txt")

    with open(prompt_path, "r", encoding="utf-8") as file:
        return file.read()


def moderator_agent(conversation):
    prompt = load_prompt()

    response = client.responses.create(
        model="gpt-5-mini",
        instructions=prompt,
        input=conversation
    )

    return response.output_text
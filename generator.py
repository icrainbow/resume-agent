import os
import openai
from prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from schemas import ResumeSchema
# 从 typing 导入 List 和 Union
from typing import List, Union

class ResumeGenerator:
    """
    一个封装了简历生成所有逻辑的工具箱。
    """
    def __init__(self):
        # 在创建工具箱实例时，就自动设置好 API Key
        # 注意：这里我们假设 .env 文件已经被主程序加载
        openai.api_key = os.getenv("OPENAI_API_KEY")
        if not openai.api_key:
            raise ValueError("OPENAI_API_KEY 环境变量未设置！请确保在主程序中加载了 .env 文件。")

    def generate(self, resume_text: str, jd_text: str) -> Union[ResumeSchema, None]:
        """调用 LLM 生成优化后的简历 JSON"""
        user_prompt = USER_PROMPT_TEMPLATE.format(resume_text=resume_text, jd_text=jd_text)
        
        print("--- 正在调用 AI 进行简历优化，请稍候... ---")
        
        try:
            response = openai.chat.completions.create(
                model="gpt-3.5-turbo", # 如果预算充足，可以换成 gpt-4o 或 gpt-4-turbo
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"}
            )
            response_content = response.choices[0].message.content
            print("--- AI 返回结果，正在进行格式验证... ---")
            
            validated_resume = ResumeSchema.model_validate_json(response_content)
            print("--- 格式验证成功！ ---")
            return validated_resume
        except Exception as e:
            print(f"在调用 AI 或验证数据时发生错误: {e}")
            # 打印原始返回内容，便于调试
            if 'response_content' in locals():
                print("--- AI 原始返回内容 ---")
                print(response_content)
            return None

    def find_placeholders(self, resume_data: ResumeSchema) -> List[str]:
        """
        一个简单的规则引擎，用于查找生成内容中的占位符。
        """
        placeholders = []
        
        # 检查个人总结
        if "[请在此处补充" in resume_data.summary:
            placeholders.append(f"个人总结: {resume_data.summary}")

        # 检查工作经历
        for exp in resume_data.work_experiences:
            for duty in exp.duties:
                if "[请在此处补充" in duty:
                    placeholders.append(f"工作经历 ({exp.job_title} at {exp.company}): {duty}")
        
        return placeholders
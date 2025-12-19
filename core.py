# core.py (Day 5 - Prompt V2)

import os
import json
from openai import OpenAI
from pydantic import BaseModel, Field, field_validator
from typing import List, Union

# --- 1. 定义数据结构 (Pydantic Models) ---
# (这部分完全没有变化，它就是我们的“建筑蓝图”)
class ContactInfo(BaseModel):
    email: str = Field(..., description="求职者的电子邮箱")
    phone: str = Field(..., description="求职者的电话号码")
    linkedin: str = Field(..., description="求职者的领英个人资料链接 (如果没有则留空)")

class WorkExperience(BaseModel):
    company: str = Field(..., description="公司名称")
    job_title: str = Field(..., description="职位名称")
    start_date: str = Field(..., description="开始日期 (格式: YYYY-MM)")
    end_date: str = Field(..., description="结束日期 (格式: YYYY-MM 或 '至今')")
    achievements: List[str] = Field(..., description="使用 STAR 法则描述的3-5条关键职责和成就")

class ProjectExperience(BaseModel):
    project_name: str = Field(..., description="项目名称")
    start_date: str = Field(..., description="项目开始日期 (格式: YYYY-MM)")
    end_date: str = Field(..., description="项目结束日期 (格式: YYYY-MM)")
    description: str = Field(..., description="项目的简要描述")
    contributions: List[str] = Field(..., description="个人在项目中的2-4条具体贡献")

class OptimizedResume(BaseModel):
    full_name: str = Field(..., description="求职者全名")
    contact_info: ContactInfo = Field(..., description="联系信息")
    summary: str = Field(..., description="3-5句话的个人简介，突出与目标职位的匹配度")
    work_experiences: List[WorkExperience] = Field(..., description="工作经历列表")
    project_experiences: List[ProjectExperience] = Field(..., description="项目经历列表")
    skills: List[str] = Field(..., description="与职位相关的技能关键词列表 (例如: Python, Pytorch, Gradio)")

    @field_validator('*', mode='before')
    def empty_str_to_none(cls, v):
        if v == "":
            return None
        return v

# --- 2. 定义核心的 AI 调用逻辑 ---

class ResumeGenerator:
    def __init__(self, api_key: str, model: str = "gpt-4o"):
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def generate(self, resume_text: str, jd_text: str) -> Union[OptimizedResume, None]:
        """根据原始简历和JD，生成优化后的简历数据"""
        
        # --- MODIFIED HERE: The new, much stricter prompt ---
        prompt = f"""
        你是一位世界级的简历优化专家和 Prompt 工程师，你的任务是严格、精确地按照指令输出 JSON。

        **任务:**
        根据提供的 [原始简历] 和 [职位描述(JD)]，提取、优化并结构化信息。

        **输出格式要求 (必须严格遵守):**
        你必须输出一个单一的、结构完整的 JSON 对象。
        JSON 的顶级键必须是: "full_name", "contact_info", "summary", "work_experiences", "project_experiences", "skills"。
        绝对不允许在顶级添加任何其他键，比如 "personal_information"。

        **具体字段规则:**
        1. `full_name`: 字符串。
        2. `contact_info`: 包含 "email", "phone", "linkedin" 的对象。
        3. `summary`: 字符串。
        4. `work_experiences`: 包含工作经历对象的列表。
        5. `project_experiences`: 包含项目经历对象的列表。
        6. `skills`: **必须是一个字符串的扁平列表 (flat list of strings)**, 例如 ["Python", "Docker", "SQL"]。绝对不允许将其构造成一个包含分类的字典。

        **示例输出结构:**
        ```json
        {{
            "full_name": "张三",
            "contact_info": {{
                "email": "zhangsan@email.com",
                "phone": "13800138000",
                "linkedin": "linkedin.com/in/zhangsan"
            }},
            "summary": "...",
            "work_experiences": [
                {{
                    "company": "...",
                    "job_title": "...",
                    "start_date": "...",
                    "end_date": "...",
                    "achievements": ["...", "..."]
                }}
            ],
            "project_experiences": [
                {{
                    "project_name": "...",
                    "start_date": "...",
                    "end_date": "...",
                    "description": "...",
                    "contributions": ["...", "..."]
                }}
            ],
            "skills": ["Python", "Gradio", "OpenAI API", "Pydantic"]
        }}
        ```

        如果原始简历缺少某些信息，请使用占位符，例如 "[请在此处填写]"。
        不要输出任何 JSON 之外的解释、注释或任何其他文本。你的回答必须以 `{{` 开始，并以 `}}` 结束。

        ---
        [原始简历]
        {resume_text}
        ---
        [职位描述(JD)]
        {jd_text}
        ---
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是一个简历优化助手，只会以严格定义的JSON格式输出结果。"},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"}
            )
            response_json = response.choices[0].message.content
            # 打印 AI 返回的原始 JSON，方便调试
            print("--- AI Raw JSON Response ---")
            print(response_json)
            print("--------------------------")
            optimized_data = json.loads(response_json)
            return OptimizedResume.model_validate(optimized_data)
        except Exception as e:
            print(f"调用OpenAI API或解析JSON时出错: {e}")
            return None

    def find_placeholders(self, optimized_resume: OptimizedResume) -> List[str]:
        """查找优化后简历中需要用户手动补充的信息"""
        # (这部分没有变化)
        placeholders = []
        resume_dict = optimized_resume.model_dump()
        
        def find_in_dict(d, path=""):
            for k, v in d.items():
                new_path = f"{path} -> {k}" if path else k
                if isinstance(v, dict):
                    find_in_dict(v, new_path)
                elif isinstance(v, list):
                    for i, item in enumerate(v):
                        if isinstance(item, dict) or isinstance(item, list):
                            find_in_dict(item, f"{new_path}[{i}]")
                        elif isinstance(item, str) and ("[请在此处" in item or "占位符" in item):
                            placeholders.append(f"在 {new_path}[{i}] 发现占位符: {item}")
                elif isinstance(v, str) and ("[请在此处" in v or "占位符" in v):
                    placeholders.append(f"在 {new_path} 发现占位符: {v}")

        find_in_dict(resume_dict)
        return placeholders

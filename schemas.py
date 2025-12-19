from pydantic import BaseModel, Field
from typing import List, Optional

# 定义“工作经历”的格式
class WorkExperience(BaseModel):
    job_title: str = Field(description="职位名称")
    company: str = Field(description="公司名称")
    start_date: str = Field(description="开始日期")
    end_date: str = Field(description="结束日期")
    duties: List[str] = Field(description="工作职责和成就列表")

# 定义“教育背景”的格式
class Education(BaseModel):
    school: str = Field(description="学校名称")
    degree: str = Field(description="学位")
    major: str = Field(description="专业")
    graduation_date: str = Field(description="毕业日期")

# 定义整个简历的顶级格式
class ResumeSchema(BaseModel):
    full_name: str = Field(description="求职者全名")
    email: str = Field(description="电子邮箱")
    phone: str = Field(description="电话号码")
    summary: str = Field(description="个人总结，2-3句话")
    work_experiences: List[WorkExperience] = Field(description="工作经历列表")
    educations: List[Education] = Field(description="教育背景列表")
    skills: List[str] = Field(description="掌握的技能列表")

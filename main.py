from dotenv import load_dotenv
from parsers import parse_docx, parse_pdf
from generator import ResumeGenerator
import json

# 只要在程序开始时加载一次 .env 即可
# 这会读取 .env 文件并设置环境变量，比如 OPENAI_API_KEY
load_dotenv()

# --- 主程序入口 ---
if __name__ == "__main__":
    resume_file_path = "data/my_resume.docx"
    jd_file_path = "data/job_description.pdf"

    # 1. 解析文件 (Day 1 的成果)
    print("--- 正在解析本地文件... ---")
    resume_text = parse_docx(resume_file_path)
    jd_text = parse_pdf(jd_file_path)

    if resume_text and jd_text:
        # 2. 创建我们的生成器工具箱实例
        generator = ResumeGenerator()
        
        # 3. 使用工具箱的 .generate() 方法来生成简历
        optimized_resume_data = generator.generate(resume_text, jd_text)
        
        if optimized_resume_data:
            # 4. 打印漂亮的 JSON 结果
            print("\n\n🎉 简历优化完成！结果如下：\n" + "="*30)
            pretty_json = json.dumps(optimized_resume_data.model_dump(), indent=2, ensure_ascii=False)
            print(pretty_json)

            # 5. 使用工具箱的 .find_placeholders() 方法来查找需要用户注意的占位符
            placeholders_found = generator.find_placeholders(optimized_resume_data)

            if placeholders_found:
                print("\n\n⚠️ 注意！发现以下内容需要您手动补充：\n" + "="*30)
                for i, placeholder in enumerate(placeholders_found):
                    print(f"{i+1}. {placeholder}")
            else:
                print("\n\n✅ 太棒了！未发现需要手动补充的内容。")

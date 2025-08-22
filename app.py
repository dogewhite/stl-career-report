import streamlit as st
import json
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import FileResponse
from docxtpl import DocxTemplate
import os
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib3.exceptions import MaxRetryError, ProxyError
from requests.exceptions import RequestException
from typing import Dict, Any, List, Optional
import tempfile
import time

# FastAPI 应用
app = FastAPI()

# API 配置
API_KEY = os.getenv('MOONSHOT_API_KEY', 'sk-eWZq3KRYyOVQlfHUpQaPJbtbTK8012QK5wzP3ozfBf1mgrJJ')
KIMI_BASE_URL = "https://api.moonshot.cn/v1"
MOONSHOT_API_URL = "https://api.moonshot.cn/v1/chat/completions"

# 读取提示词模板
def load_prompt(file_path):
    """读取提示词文件"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        st.error(f"❌ 提示词文件未找到: {file_path}")
        return ""

# 加载四个分析提示词
CAREER_EXPERIENCE_PROMPT = load_prompt("prompt/career_experience.md")
SALARY_ANALYSIS_PROMPT = load_prompt("prompt/salary_analysis.md")
TRAJECTORY_ANALYSIS_PROMPT = load_prompt("prompt/trajectory_analysis.md")
WORK_STYLE_ANALYSIS_PROMPT = load_prompt("prompt/work_style_analysis.md")

# 创建一个带重试机制的Session
def create_requests_session():
    """创建一个带有重试机制的requests会话"""
    session = requests.Session()
    
    # 设置重试策略
    retry_strategy = Retry(
        total=3,  # 总重试次数
        backoff_factor=1,  # 重试间隔
        status_forcelist=[429, 500, 502, 503, 504],  # 需要重试的HTTP状态码
    )
    
    # 创建适配器
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    return session

def get_proxy_settings():
    """获取代理设置"""
    proxies = None
    # 检查环境变量中是否有代理设置
    http_proxy = os.getenv('HTTP_PROXY') or os.getenv('http_proxy')
    https_proxy = os.getenv('HTTPS_PROXY') or os.getenv('https_proxy')
    
    if http_proxy or https_proxy:
        proxies = {
            'http': http_proxy,
            'https': https_proxy
        }
    
    return proxies

def call_api_with_retry(url: str, headers: dict, json_data: dict, timeout: int = 180, show_ui_errors: bool = True) -> Optional[Dict[str, Any]]:
    """统一的API调用函数，带有重试和错误处理"""
    session = create_requests_session()
    proxies = get_proxy_settings()
    
    try:
        response = session.post(
            url,
            headers=headers,
            json=json_data,
            timeout=timeout,
            proxies=proxies
        )
        
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 401:
            if show_ui_errors:
                st.error("❌ API认证失败，请检查API Key是否正确")
            else:
                print("❌ API认证失败，请检查API Key是否正确")
        elif response.status_code == 429:
            error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
            if "exceeded_current_quota_error" in str(error_data):
                if show_ui_errors:
                    st.error("💳 **API配额已用完！**")
                    st.markdown("""
                    **解决方案：**
                    1. 登录 [Moonshot AI 控制台](https://platform.moonshot.cn/) 检查余额
                    2. 充值或升级套餐
                    3. 更换可用的API Key
                    4. 等待配额重置（如果是按时间限制的配额）
                    
                    **如何更换API Key：**
                    - 方法1：设置环境变量 `MOONSHOT_API_KEY=你的新key`
                    - 方法2：直接修改代码中的API_KEY变量
                    """)
                else:
                    print("💳 API配额已用完！")
            else:
                if show_ui_errors:
                    st.error("❌ 请求太频繁，请稍后再试")
                else:
                    print("❌ 请求太频繁，请稍后再试")
        else:
            if show_ui_errors:
                st.error(f"❌ API请求失败: HTTP {response.status_code}")
                st.code(response.text)
            else:
                print(f"❌ API请求失败: HTTP {response.status_code}: {response.text}")
        
    except ProxyError as e:
        if show_ui_errors:
            st.error("❌ 代理连接失败")
            st.info("💡 请检查代理设置或尝试直接连接")
            st.code(str(e))
        else:
            print(f"❌ 代理连接失败: {e}")
    except MaxRetryError as e:
        if show_ui_errors:
            st.error("❌ 连接重试次数超限")
            st.info("💡 请检查网络连接是否稳定")
            st.code(str(e))
        else:
            print(f"❌ 连接重试次数超限: {e}")
    except RequestException as e:
        if show_ui_errors:
            st.error("❌ 网络请求异常")
            st.info("💡 请检查网络连接")
            st.code(str(e))
        else:
            print(f"❌ 网络请求异常: {e}")
    except Exception as e:
        if show_ui_errors:
            st.error(f"❌ 发生未知错误: {str(e)}")
        else:
            print(f"❌ 发生未知错误: {str(e)}")
    
    return None

def upload_file_to_kimi(file_content: bytes, filename: str) -> Optional[str]:
    """上传文件到Kimi API"""
    url = f"{KIMI_BASE_URL}/files"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json"
    }
    files = {
        'file': (filename, file_content, 'application/octet-stream'),
        'purpose': (None, 'file-extract')
    }
    try:
        resp = requests.post(url, headers=headers, files=files, timeout=30)
        if resp.status_code == 200:
            return resp.json().get('id')
        elif resp.status_code == 401:
            st.error("API认证失败，请检查API Key是否正确")
        else:
            st.error(f"Kimi文件上传失败: {resp.status_code}, {resp.text}")
    except Exception as e:
        st.error(f"Kimi文件上传异常: {e}")
    return None

def check_file_status(file_id: str) -> bool:
    """检查文件是否已处理完成"""
    url = f"{KIMI_BASE_URL}/files/{file_id}"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            file_info = resp.json()
            status = file_info.get('status', '')
            completed_statuses = ['processed', 'completed', 'ready', 'finished', 'success', 'ok']
            return status in completed_statuses
        elif resp.status_code == 401:
            st.error("API认证失败，请检查API Key是否正确")
    except Exception as e:
        st.error(f"检查文件状态异常: {e}")
    return False

def read_file_content(file_id: str) -> Optional[str]:
    """读取文件内容"""
    url = f"{KIMI_BASE_URL}/files/{file_id}/content"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code == 200:
            return resp.text
        elif resp.status_code == 401:
            st.error("API认证失败，请检查API Key是否正确")
        else:
            st.error(f"读取文件内容失败: {resp.status_code}, {resp.text}")
    except Exception as e:
        st.error(f"读取文件内容异常: {e}")
    return None

def call_analysis_api(content: str, prompt: str, analysis_type: str, log_callback=None) -> Optional[Dict[str, Any]]:
    """调用 Moonshot API 进行简历分析"""
    def log(message):
        if log_callback:
            log_callback(f"[{analysis_type}] {message}")
    
    log("开始分析...")
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    # 在提示词中添加对跨页内容的处理说明
    enhanced_prompt = prompt + """

注意：文本内容可能包含跨页的段落。请在分析时：
1. 注意上下文连贯性
2. 将可能被分割的段落视为完整内容
3. 重点关注句子的语义连贯性而不是形式分割
"""
    
    data = {
        "model": "moonshot-v1-128k",
        "messages": [
            {"role": "system", "content": enhanced_prompt},
            {"role": "user", "content": str(content)}  # 确保content是字符串
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "max_tokens": 32768
    }
    
    try:
        log("正在调用API...")
        start_time = time.time()
        
        response_data = call_api_with_retry(MOONSHOT_API_URL, headers, data, show_ui_errors=False)
        
        api_time = time.time() - start_time
        log(f"API调用完成，耗时: {api_time:.1f}秒")
        
        if response_data:
            if 'choices' in response_data and len(response_data['choices']) > 0:
                content = response_data['choices'][0]['message']['content']
                log(f"获得响应，长度: {len(content)} 字符")
                
                try:
                    # 尝试解析JSON
                    result = json.loads(content)
                    log("JSON解析成功")
                    return result
                except json.JSONDecodeError as e:
                    log(f"JSON解析失败: {e}")
                    return None
            else:
                log("API响应中没有找到有效内容")
                return None
        else:
            log("API返回空响应")
            return None
            
    except Exception as e:
        log(f"API调用失败: {str(e)}")
        return None

def analyze_career_experience(content: str, log_callback=None) -> Optional[Dict[str, Any]]:
    """工作经历分析"""
    return call_analysis_api(content, CAREER_EXPERIENCE_PROMPT, "工作经历", log_callback)

def analyze_salary(content: str, log_callback=None) -> Optional[Dict[str, Any]]:
    """薪资分析"""
    return call_analysis_api(content, SALARY_ANALYSIS_PROMPT, "薪资", log_callback)

def analyze_trajectory(content: str, log_callback=None) -> Optional[Dict[str, Any]]:
    """生涯轨迹分析"""
    return call_analysis_api(content, TRAJECTORY_ANALYSIS_PROMPT, "生涯轨迹", log_callback)

def analyze_work_style(content: str, log_callback=None) -> Optional[Dict[str, Any]]:
    """工作风格分析"""
    return call_analysis_api(content, WORK_STYLE_ANALYSIS_PROMPT, "工作风格", log_callback)

def extract_resume_content(file_ids: List[str]) -> Optional[str]:
    """使用Kimi提取简历文件的原始文本内容"""
    if not file_ids:
        return None
    
    try:
        st.info("📖 正在获取文件内容...")
        
        # 第一步：获取所有文件的原始文本内容
        all_file_contents = []
        for i, file_id in enumerate(file_ids, 1):
            st.info(f"📄 正在读取文件 {i}/{len(file_ids)}...")
            
            # 使用官方API方式获取文件内容
            file_content_url = f"{KIMI_BASE_URL}/files/{file_id}/content"
            headers = {
                "Authorization": f"Bearer {API_KEY}",
                "Accept": "text/plain"  # 获取纯文本内容
            }
            
            response = requests.get(file_content_url, headers=headers, timeout=30)
            if response.status_code == 200:
                file_content = response.text
                if file_content and file_content.strip():
                    all_file_contents.append(file_content.strip())
                    st.success(f"✅ 文件 {i} 内容获取成功 ({len(file_content)} 字符)")
                else:
                    st.warning(f"⚠️ 文件 {i} 内容为空")
            else:
                st.error(f"❌ 文件 {i} 内容获取失败: {response.status_code}")
                continue
        
        if not all_file_contents:
            st.error("❌ 无法获取任何文件内容")
            return None
        
        # 合并所有文件内容
        combined_content = "\n\n---文件分隔符---\n\n".join(all_file_contents)
        
        # 第二步：使用Chat Completion让Kimi结构化处理内容
        st.info("🤖 正在使用Kimi结构化处理文件内容...")
        
        extract_prompt = "请你仔细阅读这份简历文件，将简历内容用结构清晰地方式用文本呈现出来。直接输出结果不要添加任何解释文字。"
        
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        # 按照官方示例的方式构建消息
        data = {
            "model": "moonshot-v1-128k",
            "messages": [
                {
                    "role": "system",
                    "content": extract_prompt
                },
                {
                    "role": "system", 
                    "content": combined_content  # 将文件内容作为system消息
                },
                {
                    "role": "user", 
                    "content": "请将上述简历内容用结构清晰的方式重新整理并输出"
                }
            ],
            "temperature": 0.1,
            "max_tokens": 32768
        }
        
        # 调试信息
        st.write("🔍 处理信息：")
        st.write(f"- 合并内容长度: {len(combined_content)} 字符")
        st.write(f"- 文件数量: {len(all_file_contents)}")
        
        response_data = call_api_with_retry(MOONSHOT_API_URL, headers, data, show_ui_errors=True)
        
        if response_data and 'choices' in response_data and len(response_data['choices']) > 0:
            structured_content = response_data['choices'][0]['message']['content']
            if structured_content and structured_content.strip():
                st.success("✅ 简历内容结构化处理成功")
                return structured_content.strip()
            else:
                st.error("❌ 结构化处理后内容为空")
                # 如果结构化失败，返回原始合并内容
                st.info("📋 返回原始文件内容")
                return combined_content
        else:
            st.error("❌ 结构化处理失败，返回原始内容")
            return combined_content
            
    except Exception as e:
        st.error(f"❌ 提取文件内容时发生错误：{str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return None

# 原来的并行分析函数已被移除，现在使用单独的分析按钮

def init_session_state():
    """初始化session state"""
    if 'resume_file_ids' not in st.session_state:
        st.session_state.resume_file_ids = None
    if 'resume_content' not in st.session_state:
        st.session_state.resume_content = None
    if 'raw_resume_content' not in st.session_state:
        st.session_state.raw_resume_content = None
    if 'analysis_results' not in st.session_state:
        st.session_state.analysis_results = {}
    if 'career_analysis' not in st.session_state:
        st.session_state.career_analysis = None
    if 'salary_analysis' not in st.session_state:
        st.session_state.salary_analysis = None
    if 'trajectory_analysis' not in st.session_state:
        st.session_state.trajectory_analysis = None
    if 'work_style_analysis' not in st.session_state:
        st.session_state.work_style_analysis = None
    if 'merged_analysis' not in st.session_state:
        st.session_state.merged_analysis = None
    if 'render_result' not in st.session_state:
        st.session_state.render_result = None
    if 'processing_stage' not in st.session_state:
        st.session_state.processing_stage = 0
    if 'current_stage_text' not in st.session_state:
        st.session_state.current_stage_text = None
    if 'content_extracted' not in st.session_state:
        st.session_state.content_extracted = False

def show_stage_status():
    """显示当前处理阶段状态"""
    stages = {
        0: ("⚪ 未开始处理", ""),
        1: ("📤 文件上传", "正在上传文件..."),
        2: ("📄 简历分析", "正在进行四项分析..."),
        3: ("✅ 处理完成", "")
    }
    
    st.sidebar.markdown("#### 处理进度")
    current_stage = st.session_state.processing_stage
    
    for stage_num, (stage_desc, default_text) in stages.items():
        if stage_num < current_stage:
            # 已完成的阶段
            st.sidebar.success(stage_desc)
        elif stage_num == current_stage:
            # 当前正在处理的阶段
            processing_text = st.session_state.current_stage_text or default_text
            if processing_text:
                st.sidebar.info(f"🔄 {stage_desc}")
                st.sidebar.text(processing_text)
            else:
                st.sidebar.info(stage_desc)
        else:
            # 未开始的阶段
            st.sidebar.text(stage_desc)
    
    # 显示暂存的数据（折叠面板）
    if st.session_state.processing_stage > 0:
        st.sidebar.markdown("---")
        with st.sidebar.expander("查看暂存数据"):
            if st.session_state.processing_stage > 0:
                file_ids = {
                    "简历文件ID": st.session_state.resume_file_ids or []
                }
                st.json(file_ids)
            if st.session_state.processing_stage > 2 and st.session_state.analysis_results:
                st.json(st.session_state.analysis_results)

def show_processing_status(message: str, progress_value: Optional[float] = None):
    """显示处理状态"""
    st.session_state.current_stage_text = message
    if progress_value is not None:
        st.progress(progress_value, text=message)
    else:
        st.info(message)

def clear_session():
    """清除所有session数据"""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    init_session_state()  # 重新初始化session state
    st.success("✅ 所有数据已清除")

# process_with_status函数已被移除，现在使用单独的分析按钮

def process_single_analysis(analysis_type: str, content: str) -> bool:
    """处理单项分析"""
    analysis_names = {
        "career_experience": ("📋 工作经历分析", analyze_career_experience, "career_analysis"),
        "salary": ("💰 薪资分析", analyze_salary, "salary_analysis"),
        "trajectory": ("📈 生涯轨迹分析", analyze_trajectory, "trajectory_analysis"),
        "work_style": ("🎯 工作风格分析", analyze_work_style, "work_style_analysis")
    }
    
    if analysis_type not in analysis_names:
        st.error(f"❌ 未知的分析类型: {analysis_type}")
        return False
    
    name, analysis_func, session_key = analysis_names[analysis_type]
    
    try:
        st.info(f"🚀 开始{name}...")
        
        # 显示分析进度
        progress_bar = st.progress(0, f"正在进行{name}...")
        status_placeholder = st.empty()
        
        def log_callback(message):
            status_placeholder.text(f"📝 {message}")
        
        # 执行分析
        progress_bar.progress(0.3, f"正在调用API进行{name}...")
        result = analysis_func(content, log_callback)
        
        progress_bar.progress(0.8, f"{name}处理中...")
        
        if result:
            # 保存结果到session state
            setattr(st.session_state, session_key, result)
            st.session_state.analysis_results[analysis_type] = result
            
            progress_bar.progress(1.0, f"✅ {name}完成!")
            st.success(f"✅ {name}成功完成!")
            
            # 显示结果预览
            with st.expander(f"👀 {name}结果预览", expanded=False):
                st.json(result)
            
            return True
        else:
            progress_bar.progress(1.0, f"❌ {name}失败")
            st.error(f"❌ {name}失败")
            return False
            
    except Exception as e:
        st.error(f"❌ {name}过程中发生错误：{str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return False

def merge_analysis_data() -> Dict[str, Any]:
    """合并四项分析数据为标准格式"""
    merged_data = {}
    
    try:
        # 工作经历分析
        if st.session_state.career_analysis:
            career_data = st.session_state.career_analysis
            # 提取工作经历信息，根据实际分析结果结构调整
            if 'career_experiences' in career_data:
                merged_data['career_experiences'] = career_data['career_experiences']
            elif 'experiences' in career_data:
                merged_data['career_experiences'] = career_data['experiences']
            else:
                # 如果没有结构化数据，创建默认结构
                merged_data['career_experiences'] = []
        
        # 薪资分析
        if st.session_state.salary_analysis:
            salary_data = st.session_state.salary_analysis
            # 提取薪资历史
            if 'salary_history' in salary_data:
                merged_data['salary_history'] = salary_data['salary_history']
            else:
                merged_data['salary_history'] = []
            
            # 提取薪资分析文本
            if 'salary_analysis' in salary_data:
                merged_data['salary_analysis'] = salary_data['salary_analysis']
            elif 'analysis' in salary_data:
                merged_data['salary_analysis'] = salary_data['analysis']
            else:
                merged_data['salary_analysis'] = "薪资分析数据暂不可用"
        
        # 生涯轨迹分析
        if st.session_state.trajectory_analysis:
            trajectory_data = st.session_state.trajectory_analysis
            # 提取轨迹分析文本
            if 'trajectory_analysis' in trajectory_data:
                merged_data['trajectory_analysis'] = trajectory_data['trajectory_analysis']
            elif 'analysis' in trajectory_data:
                merged_data['trajectory_analysis'] = trajectory_data['analysis']
            else:
                merged_data['trajectory_analysis'] = "生涯轨迹分析数据暂不可用"
            
            # 提取轨迹指标
            if 'trajectory_metrics' in trajectory_data:
                merged_data['trajectory_metrics'] = trajectory_data['trajectory_metrics']
            elif 'metrics' in trajectory_data:
                merged_data['trajectory_metrics'] = trajectory_data['metrics']
            else:
                merged_data['trajectory_metrics'] = {}
        
        # 工作风格分析
        if st.session_state.work_style_analysis:
            work_style_data = st.session_state.work_style_analysis
            # 提取工作风格分析文本
            if 'work_style_analysis' in work_style_data:
                merged_data['work_style_analysis'] = work_style_data['work_style_analysis']
            elif 'analysis' in work_style_data:
                merged_data['work_style_analysis'] = work_style_data['analysis']
            else:
                merged_data['work_style_analysis'] = "工作风格分析数据暂不可用"
            
            # 提取工作风格指标
            if 'work_style_metrics' in work_style_data:
                merged_data['work_style_metrics'] = work_style_data['work_style_metrics']
            elif 'metrics' in work_style_data:
                merged_data['work_style_metrics'] = work_style_data['metrics']
            else:
                merged_data['work_style_metrics'] = {}
        
        # 如果某些字段缺失，设置默认值
        if 'career_experiences' not in merged_data:
            merged_data['career_experiences'] = []
        if 'salary_history' not in merged_data:
            merged_data['salary_history'] = []
        if 'salary_analysis' not in merged_data:
            merged_data['salary_analysis'] = "薪资分析数据暂不可用"
        if 'trajectory_analysis' not in merged_data:
            merged_data['trajectory_analysis'] = "生涯轨迹分析数据暂不可用"
        if 'work_style_analysis' not in merged_data:
            merged_data['work_style_analysis'] = "工作风格分析数据暂不可用"
        if 'trajectory_metrics' not in merged_data:
            merged_data['trajectory_metrics'] = {}
        if 'work_style_metrics' not in merged_data:
            merged_data['work_style_metrics'] = {}
        
        return merged_data
        
    except Exception as e:
        st.error(f"❌ 合并分析数据时发生错误：{str(e)}")
        return {}

def process_merge_analysis() -> bool:
    """处理分析数据合并"""
    try:
        # 检查是否有足够的分析数据
        completed_analyses = [
            st.session_state.career_analysis,
            st.session_state.salary_analysis,
            st.session_state.trajectory_analysis,
            st.session_state.work_style_analysis
        ]
        
        completed_count = sum(1 for analysis in completed_analyses if analysis is not None)
        
        if completed_count == 0:
            st.error("❌ 没有可合并的分析数据，请先完成至少一项分析")
            return False
        
        if completed_count < 4:
            st.warning(f"⚠️ 仅有 {completed_count}/4 项分析完成，将基于现有数据进行合并")
        
        # 进行数据合并
        st.info("🔄 正在合并分析数据...")
        progress_bar = st.progress(0, "正在整理数据结构...")
        
        progress_bar.progress(0.3, "正在提取工作经历数据...")
        merged_data = merge_analysis_data()
        
        progress_bar.progress(0.6, "正在标准化数据格式...")
        
        if not merged_data:
            progress_bar.progress(1.0, "❌ 合并失败")
            st.error("❌ 数据合并失败")
            return False
        
        progress_bar.progress(1.0, "✅ 合并完成!")
        
        # 保存合并结果到session state
        st.session_state.merged_analysis = merged_data
        
        st.success(f"✅ 分析数据合并成功！已整合 {completed_count} 项分析结果")
        
        return True
        
    except Exception as e:
        st.error(f"❌ 合并过程中发生错误：{str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return False

def send_to_render_api(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """发送数据到渲染API"""
    try:
        VERCEL_URL = "https://www.zxyang.xin"
        
        st.info("🚀 正在发送数据到渲染API...")
        
        # 发送到API
        response = requests.post(
            f"{VERCEL_URL}/api/render",
            json=data,  # 使用json参数自动序列化
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            st.success("✅ 渲染API调用成功!")
            return result
        else:
            st.error(f"❌ API调用失败: HTTP {response.status_code}")
            st.code(response.text)
            return None
            
    except requests.exceptions.Timeout:
        st.error("❌ API调用超时，请稍后重试")
        return None
    except requests.exceptions.ConnectionError:
        st.error("❌ 无法连接到渲染API")
        return None
    except Exception as e:
        st.error(f"❌ 发送到渲染API时发生错误：{str(e)}")
        return None

def process_render_report() -> bool:
    """处理报告渲染"""
    try:
        if not st.session_state.merged_analysis:
            st.error("❌ 没有可渲染的合并数据，请先合并分析数据")
            return False
        
        # 发送到渲染API
        progress_bar = st.progress(0, "正在准备数据...")
        
        progress_bar.progress(0.3, "正在发送到渲染API...")
        api_result = send_to_render_api(st.session_state.merged_analysis)
        
        if not api_result:
            progress_bar.progress(1.0, "❌ 渲染失败")
            return False
        
        progress_bar.progress(0.8, "正在处理渲染结果...")
        
        # 保存渲染结果
        st.session_state.render_result = api_result
        
        progress_bar.progress(1.0, "✅ 渲染完成!")
        st.success("✅ 简历报告渲染成功!")
        
        return True
        
    except Exception as e:
        st.error(f"❌ 渲染过程中发生错误：{str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return False

# 原来的统一分析函数已被移除，现在使用单独的分析按钮

def main():
    st.set_page_config(
        page_title="简历分析助手",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 初始化session state
    init_session_state()
    
    # 在侧边栏顶部显示标题
    st.sidebar.markdown("# 简历分析助手")
    
    # 显示处理阶段
    show_stage_status()
    
    # 添加重置按钮到侧边栏
    if st.sidebar.button("🔄 重置所有数据", key="reset_button"):
        clear_session()
        st.rerun()
    
    # 创建简历上传区域
    st.markdown("### 📄 上传简历文件")
    st.markdown("支持格式：PDF、DOC、DOCX、TXT、XLS、XLSX、JPG、PNG（可多选）")
    
    resume_files = st.file_uploader(
        "选择简历文件（可多选）",
        type=["pdf", "doc", "docx", "txt", "xls", "xlsx", "jpg", "png"],
        accept_multiple_files=True
    )
    
    # 处理按钮
    col1, col2, col3 = st.columns([1,1,1])
    
    # 第一步：读取简历按钮
    with col1:
        if st.button("📖 读取简历", use_container_width=True, disabled=not resume_files):
            if not resume_files:
                st.error("❌ 请至少上传一个简历文件")
            else:
                show_processing_status("📤 正在上传文件...")
                try:
                    # 上传简历文件到Kimi
                    resume_file_ids = []
                    for resume_file in resume_files:
                        file_id = upload_file_to_kimi(resume_file.read(), resume_file.name)
                        if not file_id:
                            st.error(f"❌ 简历文件 {resume_file.name} 上传失败")
                            continue
                        resume_file_ids.append(file_id)
                        st.success(f"✅ 简历文件 {resume_file.name} 上传成功")
                    
                    if not resume_file_ids:
                        st.error("❌ 所有简历文件上传失败")
                        return
                    
                    st.session_state.resume_file_ids = resume_file_ids
                    
                    # 等待文件处理完成
                    show_processing_status("⏳ 等待文件处理完成...", 0)
                    
                    total_files = len(resume_file_ids)
                    for idx, file_id in enumerate(resume_file_ids, 1):
                        max_wait = 30  # 最多等待30秒
                        while max_wait > 0 and not check_file_status(file_id):
                            time.sleep(2)
                            max_wait -= 2
                            progress = (idx - 1 + (30 - max_wait) / 30) / total_files
                            show_processing_status(
                                f"⏳ 等待文件处理完成（剩余{max_wait}秒）...",
                                progress
                            )
                        if max_wait <= 0:
                            st.error("❌ 文件处理超时")
                            return
                    
                    # 使用Kimi提取文本内容
                    raw_content = extract_resume_content(resume_file_ids)
                    if raw_content:
                        st.session_state.raw_resume_content = raw_content
                        st.session_state.content_extracted = True
                        st.success("✅ 简历内容读取完成")
                        st.rerun()
                    else:
                        st.error("❌ 简历内容提取失败")
                        
                except Exception as e:
                    st.error(f"❌ 文件处理时发生错误：{str(e)}")
    
    # 显示提取的内容（如果已经提取）
    if st.session_state.content_extracted and st.session_state.raw_resume_content:
        st.markdown("---")
        st.markdown("## 📄 提取的简历内容")
        
        # 内容统计
        char_count = len(st.session_state.raw_resume_content)
        word_count = len(st.session_state.raw_resume_content.split())
        line_count = len(st.session_state.raw_resume_content.split('\n'))
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("字符数", f"{char_count:,}")
        with col2:
            st.metric("词数", f"{word_count:,}")
        with col3:
            st.metric("行数", f"{line_count:,}")
        
        # 内容预览和编辑
        with st.expander("👀 查看和编辑提取的内容", expanded=True):
            # 可编辑的文本区域
            edited_content = st.text_area(
                "提取的内容（可编辑）",
                value=st.session_state.raw_resume_content,
                height=400,
                key="editable_content"
            )
            
            # 如果内容被编辑，更新session state
            if edited_content != st.session_state.raw_resume_content:
                if st.button("💾 保存修改", key="save_content_changes"):
                    st.session_state.raw_resume_content = edited_content
                    st.success("✅ 内容修改已保存")
                    st.rerun()
                else:
                    st.info("📝 检测到内容修改，点击'保存修改'按钮确认更改")
        
        # 重新提取按钮
        if st.button("🔄 重新提取内容", key="re_extract_content"):
            st.session_state.content_extracted = False
            st.session_state.raw_resume_content = None
            st.info("请重新点击'读取简历'按钮")
            st.rerun()
    
    # 第二步：四个分析按钮
    if st.session_state.content_extracted and st.session_state.raw_resume_content:
        st.markdown("---")
        st.markdown("## 🔬 选择分析项目")
        st.write("请选择要进行的分析类型（可以逐个进行）：")
        
        # 创建四个分析按钮
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            # 工作经历分析按钮
            career_done = st.session_state.career_analysis is not None
            career_icon = "✅" if career_done else "📋"
            if st.button(f"{career_icon} 工作经历分析", use_container_width=True, key="career_btn"):
                if process_single_analysis("career_experience", st.session_state.raw_resume_content):
                    st.rerun()
        
        with col2:
            # 薪资分析按钮
            salary_done = st.session_state.salary_analysis is not None
            salary_icon = "✅" if salary_done else "💰"
            if st.button(f"{salary_icon} 薪资分析", use_container_width=True, key="salary_btn"):
                if process_single_analysis("salary", st.session_state.raw_resume_content):
                    st.rerun()
        
        with col3:
            # 生涯轨迹分析按钮
            trajectory_done = st.session_state.trajectory_analysis is not None
            trajectory_icon = "✅" if trajectory_done else "📈"
            if st.button(f"{trajectory_icon} 生涯轨迹分析", use_container_width=True, key="trajectory_btn"):
                if process_single_analysis("trajectory", st.session_state.raw_resume_content):
                    st.rerun()
        
        with col4:
            # 工作风格分析按钮
            work_style_done = st.session_state.work_style_analysis is not None
            work_style_icon = "✅" if work_style_done else "🎯"
            if st.button(f"{work_style_icon} 工作风格分析", use_container_width=True, key="work_style_btn"):
                if process_single_analysis("work_style", st.session_state.raw_resume_content):
                    st.rerun()
        
        # 显示分析进度
        completed_analyses = sum([
            st.session_state.career_analysis is not None,
            st.session_state.salary_analysis is not None,
            st.session_state.trajectory_analysis is not None,
            st.session_state.work_style_analysis is not None
        ])
        
        if completed_analyses > 0:
            st.progress(completed_analyses / 4, f"分析进度: {completed_analyses}/4 项完成")
            
            # 一键完成所有剩余分析
            if completed_analyses < 4:
                if st.button("🚀 完成所有剩余分析", use_container_width=True):
                    remaining_analyses = []
                    if not st.session_state.career_analysis:
                        remaining_analyses.append("career_experience")
                    if not st.session_state.salary_analysis:
                        remaining_analyses.append("salary")
                    if not st.session_state.trajectory_analysis:
                        remaining_analyses.append("trajectory")
                    if not st.session_state.work_style_analysis:
                        remaining_analyses.append("work_style")
                    
                    st.info(f"🔄 正在进行剩余 {len(remaining_analyses)} 项分析...")
                    
                    success_count = 0
                    for analysis_type in remaining_analyses:
                        if process_single_analysis(analysis_type, st.session_state.raw_resume_content):
                            success_count += 1
                    
                    if success_count == len(remaining_analyses):
                        st.success("🎉 所有分析已完成!")
                    else:
                        st.warning(f"⚠️ 完成了 {success_count}/{len(remaining_analyses)} 项分析")
                    
                    st.rerun()
        
        # 添加合并分析数据按钮
        if completed_analyses > 0:
            st.markdown("---")
            col_merge1, col_merge2, col_merge3 = st.columns([1,2,1])
            with col_merge2:
                if st.button("📋 合并分析数据", use_container_width=True, key="merge_data_btn"):
                    if process_merge_analysis():
                        st.rerun()
    else:
        # 如果没有提取内容，显示提示
        with col3:
            st.button("🔒 请先读取简历", use_container_width=True, disabled=True)

    # 显示已完成的分析结果
    completed_analyses = [
        ("career_analysis", "📋 工作经历分析", st.session_state.career_analysis),
        ("salary_analysis", "💰 薪资分析", st.session_state.salary_analysis),
        ("trajectory_analysis", "📈 生涯轨迹分析", st.session_state.trajectory_analysis),
        ("work_style_analysis", "🎯 工作风格分析", st.session_state.work_style_analysis)
    ]
    
    # 检查是否有任何完成的分析
    has_results = any(result is not None for _, _, result in completed_analyses)
    
    if has_results:
        st.markdown("---")
        st.markdown("## 📊 分析结果")
        
        # 创建两列布局显示结果
        col1, col2 = st.columns(2)
        
        # 左列：工作经历和生涯轨迹
        with col1:
            # 工作经历分析
            if st.session_state.career_analysis:
                with st.expander("📋 工作经历分析", expanded=True):
                    st.json(st.session_state.career_analysis)
            
            # 生涯轨迹分析
            if st.session_state.trajectory_analysis:
                with st.expander("📈 生涯轨迹分析", expanded=True):
                    trajectory_result = st.session_state.trajectory_analysis
                    # 显示分析文字
                    if 'analysis' in trajectory_result:
                        st.markdown("**分析内容：**")
                        st.write(trajectory_result['analysis'])
                    
                    # 显示定量指标
                    if 'metrics' in trajectory_result:
                        st.markdown("**定量指标：**")
                        st.json(trajectory_result['metrics'])
                    
                    # 如果没有特定字段，显示完整结果
                    if 'analysis' not in trajectory_result and 'metrics' not in trajectory_result:
                        st.json(trajectory_result)
        
        # 右列：薪资和工作风格
        with col2:
            # 薪资分析
            if st.session_state.salary_analysis:
                with st.expander("💰 薪资分析", expanded=True):
                    salary_result = st.session_state.salary_analysis
                    # 显示薪资历史
                    if 'salary_history' in salary_result:
                        st.markdown("**薪资历史：**")
                        st.json(salary_result['salary_history'])
                    
                    # 显示薪资分析
                    if 'salary_analysis' in salary_result:
                        st.markdown("**薪资分析：**")
                        st.write(salary_result['salary_analysis'])
                    
                    # 如果没有特定字段，显示完整结果
                    if 'salary_history' not in salary_result and 'salary_analysis' not in salary_result:
                        st.json(salary_result)
            
            # 工作风格分析
            if st.session_state.work_style_analysis:
                with st.expander("🎯 工作风格分析", expanded=True):
                    work_style_result = st.session_state.work_style_analysis
                    # 显示工作风格分析
                    if 'work_style_analysis' in work_style_result:
                        st.markdown("**工作风格分析：**")
                        st.write(work_style_result['work_style_analysis'])
                    
                    # 显示定量指标
                    if 'work_style_metrics' in work_style_result:
                        st.markdown("**定量指标：**")
                        st.json(work_style_result['work_style_metrics'])
                    
                    # 如果没有特定字段，显示完整结果
                    if 'work_style_analysis' not in work_style_result and 'work_style_metrics' not in work_style_result:
                        st.json(work_style_result)
        
        # 显示合并的分析数据
        if st.session_state.merged_analysis:
            st.markdown("---")
            st.markdown("## 📋 合并的分析数据")
            
            # 数据概览
            merged_data = st.session_state.merged_analysis
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                career_count = len(merged_data.get('career_experiences', []))
                st.metric("工作经历", f"{career_count} 个")
            with col2:
                salary_count = len(merged_data.get('salary_history', []))
                st.metric("薪资记录", f"{salary_count} 个")
            with col3:
                has_trajectory = 1 if merged_data.get('trajectory_metrics') else 0
                st.metric("轨迹指标", f"{has_trajectory} 项")
            with col4:
                has_style = 1 if merged_data.get('work_style_metrics') else 0
                st.metric("风格指标", f"{has_style} 项")
            
            # 显示合并后的JSON数据
            with st.expander("📄 合并后的标准JSON格式", expanded=True):
                st.json(merged_data)
            
            # 提供下载功能和渲染功能
            col_dl1, col_dl2 = st.columns(2)
            
            with col_dl1:
                json_str = json.dumps(merged_data, ensure_ascii=False, indent=2)
                st.download_button(
                    label="📥 下载合并数据 (JSON)",
                    data=json_str,
                    file_name="resume_analysis_merged.json",
                    mime="application/json",
                    use_container_width=True
                )
            
            with col_dl2:
                if st.button("🎨 生成可视化报告", use_container_width=True, key="render_report_btn"):
                    if process_render_report():
                        st.rerun()
        
        # 显示渲染结果
        if st.session_state.render_result:
            st.markdown("---")
            st.markdown("## 🎨 可视化报告")
            
            render_result = st.session_state.render_result
            
            # 显示渲染信息
            if "render_url" in render_result:
                st.success("✅ 报告渲染成功!")
                
                # 添加一些控制选项
                col_ctrl1, col_ctrl2, col_ctrl3 = st.columns([1,2,1])
                with col_ctrl2:
                    iframe_height = st.slider("调整报告高度", min_value=400, max_value=1200, value=800, step=50)
                
                # 显示iframe
                try:
                    import streamlit.components.v1 as components
                    
                    st.markdown("### 📊 简历分析报告")
                    components.iframe(
                        src=render_result["render_url"], 
                        width=1200, 
                        height=iframe_height,
                        scrolling=True
                    )
                    
                    # 显示渲染URL（可以在新窗口打开）
                    st.info(f"🔗 报告链接: {render_result['render_url']}")
                    
                    # 在新窗口打开的按钮
                    if st.button("🔗 在新窗口打开报告", key="open_new_window"):
                        st.markdown(f"""
                        <script>
                        window.open('{render_result["render_url"]}', '_blank');
                        </script>
                        """, unsafe_allow_html=True)
                        st.success("✅ 报告已在新窗口打开")
                    
                except ImportError:
                    st.error("❌ 无法导入streamlit组件库")
                    st.info(f"📋 渲染结果: {render_result}")
                except Exception as e:
                    st.error(f"❌ 显示iframe时发生错误: {str(e)}")
                    st.info(f"📋 渲染结果: {render_result}")
                    
            else:
                st.warning("⚠️ 渲染API返回的结果中没有render_url")
                st.json(render_result)
        
        # 显示原始数据选项卡
        st.markdown("---")
        with st.expander("🔍 查看所有分析数据"):
            all_results = {}
            if st.session_state.career_analysis:
                all_results['工作经历分析'] = st.session_state.career_analysis
            if st.session_state.salary_analysis:
                all_results['薪资分析'] = st.session_state.salary_analysis
            if st.session_state.trajectory_analysis:
                all_results['生涯轨迹分析'] = st.session_state.trajectory_analysis
            if st.session_state.work_style_analysis:
                all_results['工作风格分析'] = st.session_state.work_style_analysis
            
            if all_results:
                st.json(all_results)
            else:
                st.info("暂无分析结果")

if __name__ == "__main__":
    main()
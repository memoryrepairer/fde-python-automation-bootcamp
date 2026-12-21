import math
import os
import re
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

CURRENT_DIR = Path(__file__).resolve().parent
ENV_PATH = CURRENT_DIR.parent / ".env"
SOP_PATH = CURRENT_DIR / "sop_rules.md"

load_dotenv(ENV_PATH)

client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)
MODEL_NAME = os.getenv("LLM_MODEL")

STOP_WORDS = {
    "公司", "我们", "什么", "怎么", "需要", "是否", "可以",
    "一下", "帮我", "请问", "这个", "那个", "规定", "规则", "一下"
}

def tokenize(text: str) -> list[str]:
    """轻量中英文分词：提起英文/数字词 + 中文二元词(Bi-gram)"""
    text = text.lower()
    tokens = []

    # 提取英文单词和数字（如 fedex，ddp，200，321）
    tokens.extend(re.findall(r"[a-z0-9]+", text))

    # 提取练习中文片段，切分为 2 字词组（如 "保价险" -> ["保价"，"价险"]
    for segment in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(segment) == 1:
            tokens.append(segment)
        else:
            for i in range(len(segment) - 1):
                bigram = segment[i:i + 2]
                if bigram not in STOP_WORDS:
                    tokens.append(bigram)
    return tokens

def load_and_chunk_sop(file_path: Path = SOP_PATH) -> list[dict]:
    """环节 1：按Markdown 二级标题(##)将长文档切分为结构化知识块"""
    raw_text = file_path.read_text(encoding="utf-8")
    sections = re.split(r"\n(?=##)",raw_text.strip())

    chunks = []
    for section in sections:
        section = section.strip()
        # 跳过最顶部的一级大标题行，只保留带 ## 的业务章节
        if not section.startswith("## "):
            continue
        lines = section.splitlines()
        title = lines[0].replace("## ","").strip()
        content = "\n".join(lines[1:]).strip()
        chunks.append({
            "title": title,
            "content": content,
            "tokens": tokenize(f"{title} {content}")
        })
    return chunks

def retrieve_top_k(query:str,chunks:list[dict], top_k:int = 2,min_score:float= 0.5) -> list[dict]:
    """环节 2：基于 TF-IDF 权重打分，召回最相关的 Top-K 知识块"""
    query_tokens = set(tokenize(query))
    if not query_tokens or not chunks:
        return []

    total_docs = len(chunks)
    # 统计每个词在多少个知识块里出现过（用于计算逆文档频率 IDF：越稀缺的词权重越高）
    doc_freq = Counter()
    for chunk in chunks:
        for token in set(chunk["tokens"]):
            doc_freq[token] += 1

    scored_results = []
    for chunk in chunks:
        token_counts = Counter(chunk["tokens"])
        score = 0.0
        matched_words = []

        for q_token in query_tokens:
            tf = token_counts.get(q_token,0)
            if tf > 0:
                idf = math.log((total_docs +1) / (doc_freq[q_token] +1)) + 1.0
                score += (1 + math.log(tf)) * idf
                matched_words.append(q_token)
        if score >= min_score:
            scored_results.append({
                "title": chunk["title"],
                "content": chunk["content"],
                "score": round(score, 2),
                "matched_words": matched_words
            })
    # 按相关性从高到低排序，截取前 top_k 条
    scored_results.sort(key=lambda x: x["score"], reverse=True)
    return scored_results[:top_k]

def ask_sop_with_rag(question:str, chunks:list[dict]):
    """环节 3： 将检索到的知识块注入 Prompt，带引用溯源回答"""
    print(f"\n==================== 员工提问 ====================\n{question}")

    hits = retrieve_top_k(question, chunks, top_k=2)
    if not hits:
        print("[检索结果] 未命中任何相关 SOP 条款（已触发防幻觉拒答）")
        print("[助手回复] 抱歉，当前《跨境电商订单履约与售后 SOP》中未查到相关规定，建议联系业务负责人确认。")
        return

    print("[检索命中]:")
    context_blocks = []
    for idx, hit in enumerate(hits,start=1):
        print(f" Top{idx} | 《{hit['title']}》 | 得分：{hit['score']} | 命中词：{hit['matched_words']}")
        context_blocks.append(f"【条款来源：{hit['title']}】\n{hit['content']}")

    context_text = "\n\n".join(context_blocks)

    system_prompt = (
        "你是公司跨境电商合规与运营 SOP 问答助手。"
        "你必须严格依据下方提供的【参考条款】回答用户问题，并在结论末尾标明引用的条款来源（如【来源：2. 高价值订单保价与风控审批规则】）。"
        "严禁编造条款里没有写的数字或流程；如果参考条款不足以回答问题，请明确告知未查到。"
    )

    user_prompt = f"【参考条款】\n{context_text}\n\n【用户问题】\n{question}"

    response = client.chat.completions.create(
        model = MODEL_NAME,
        temperature= 0,
        timeout= 20,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
    )

    print("\n[助手回复]:")
    print(response.choices[0].message.content)

if __name__ == "__main__":
    sop_chunks = load_and_chunk_sop()
    print(f"成功加载 SOP 文档，共切分为 {len(sop_chunks)} 个知识块。")

    # 测试 1：精准命中售后条款
    ask_sop_with_rag("鞋靴订单如果是买家自己拍错码想退货，运费谁出？大概多少钱？", sop_chunks)

    # 测试 2：精准命中高价值审批与物流条款
    ask_sop_with_rag("客户下了个 240 美元的男装订单，发货前有什么强制要求？", sop_chunks)

    # 测试 3：防幻觉测试（文档里根本没写的话题）
    ask_sop_with_rag("公司正式员工一年有几天带薪年假？", sop_chunks)
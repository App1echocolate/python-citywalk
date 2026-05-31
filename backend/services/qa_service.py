import json
import re
from typing import Any, Dict

import requests


class QwenClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def answer(self, question: str, plan_payload: Dict[str, Any]) -> str:
        if not self.api_key:
            return self._fallback_answer(question, plan_payload)
        try:
            raw = self._online_answer(question, plan_payload)
            return self._sanitize(raw)
        except Exception:
            return self._sanitize(self._fallback_answer(question, plan_payload))

    def _sanitize(self, text: str) -> str:
        if not text:
            return ""
        cleaned = text
        cleaned = re.sub(r"\$\$[\s\S]*?\$\$", "", cleaned)
        cleaned = re.sub(r"\$[^$]+\$", "", cleaned)
        cleaned = re.sub(r"\\[([][\s\S]*?\\[\])]", "", cleaned)
        cleaned = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", cleaned)
        cleaned = re.sub(r"\\[a-zA-Z]+", "", cleaned)
        cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
        cleaned = re.sub(r"#{1,6}\s*", "", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    def _online_answer(self, question: str, plan_payload: Dict[str, Any]) -> str:
        url = f"{self.base_url}/chat/completions"
        content = (
            "你是 Citywalk 智能调整助手。根据下面的结构化数据回答用户问题。\n"
            "要求：纯中文自然语言，不要使用 LaTeX、Markdown 公式、星号加粗或代码块。\n"
            f"规划数据: {plan_payload}\n"
            f"用户问题: {question}"
        )
        body = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是专业的城市步行路线顾问。只用简洁中文回答，禁止 LaTeX 和 Markdown。",
                },
                {"role": "user", "content": content},
            ],
            "temperature": 0.3,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=body, headers=headers, timeout=20)
        resp.raise_for_status()
        result = resp.json()
        choices = result.get("choices", [])
        if not choices:
            return self._fallback_answer(question, plan_payload)
        return choices[0].get("message", {}).get("content", "").strip() or self._fallback_answer(question, plan_payload)

    def _fallback_answer(self, question: str, plan_payload: Dict[str, Any]) -> str:
        routes = plan_payload.get("routes", [])
        if not routes:
            return "当前没有可用路线数据，请先生成路线。"
        best = routes[0]
        poi_names = "、".join([x["name"] for x in best.get("poi_list", [])[:5]])
        return (
            f"你问的是：{question}。\n"
            f"当前推荐优先参考第1条路线，约{best.get('total_distance_km')}公里，共{best.get('poi_count', len(best.get('poi_list', [])))}个点位。\n"
            f"可重点考虑：{poi_names}。下方已为你生成微调方案，可直接选用。"
        )

    def parse_travel_intent(self, text: str) -> Dict[str, Any]:
        """从自然语言提取 city、start、keywords（JSON）。"""
        if not self.api_key:
            raise RuntimeError("未配置 QWEN_API_KEY")
        url = f"{self.base_url}/chat/completions"
        prompt = (
            "从用户描述中提取 CityWalk 规划字段，只输出 JSON，不要其他文字。\n"
            '格式：{"city":"城市名","start":"起点/地标","keywords":"逗号分隔兴趣词",'
            '"city_alternatives":["可能的城市1","可能的城市2"],"summary":"一句中文说明"}\n'
            "规则：\n"
            "- city：用户明确提到的城市必须优先填入（如 深圳、乌鲁木齐、喀什）；全国任意城市均可能\n"
            "- start：使用高德可检索的官方全称（校区/研究院/研究生院/商圈/地铁站等以实际为准）\n"
            "- 用户说「在A的B」→ city=A, start=B；不要擅自把研究院、研究生院改写成「校区」\n"
            "- keywords：夜景/咖啡/公园/文艺/博物馆/亲子/步行街等，逗号分隔\n"
            "- 同一地名可能在多个城市出现时，city 留空并在 city_alternatives 列出候选\n"
            "- 不要臆造城市；用户没提城市且无法从地标唯一推断时 city 留空\n"
            f"用户描述：{text}"
        )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你只输出合法 JSON 对象。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=body, headers=headers, timeout=20)
        resp.raise_for_status()
        result = resp.json()
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        data: Dict[str, Any] = {}
        try:
            data = json.loads(content.strip())
        except json.JSONDecodeError:
            m = re.search(r"\{[\s\S]*\}", content)
            if m:
                data = json.loads(m.group(0))
        if not isinstance(data, dict):
            raise ValueError("AI 返回格式无效")
        return data

    def _chat_json(self, prompt: str, system: str = "You output valid JSON only.", temperature: float = 0.1) -> Dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("未配置 QWEN_API_KEY")
        url = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=body, headers=headers, timeout=25)
        resp.raise_for_status()
        result = resp.json()
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        try:
            return json.loads(content.strip())
        except json.JSONDecodeError:
            m = re.search(r"\{[\s\S]*\}", content)
            if m:
                return json.loads(m.group(0))
            raise ValueError("AI 返回非 JSON")

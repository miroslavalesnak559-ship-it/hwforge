"""OpenRouter. Только бесплатный маршрут и бесплатные варианты моделей."""

import http.client
import json
import re
import urllib.request
import urllib.error


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def free_model(model):
    return model == "openrouter/free" or bool(
        re.fullmatch(r"[a-zA-Z0-9._~-]+/[a-zA-Z0-9._-]+:free", model)
    )


def _request(key, model, messages):
    if not free_model(model):
        raise ValueError("Выберите openrouter/free или модель с окончанием :free")
    if not key:
        raise ValueError(
            "Ключ не задан. Перезапустите HWForge с параметром --openrouter."
        )
    payload = dict(
        model=model,
        messages=messages,
        temperature=0.1,
        max_tokens=8192,
        reasoning={"effort": "minimal", "exclude": True},
        response_format={"type": "json_object"},
        provider={"max_price": {"prompt": 0, "completion": 0}},
    )
    reviewing = '"issues"' in messages[0]["content"]
    if reviewing:
        item = dict(
            type="object",
            additionalProperties=False,
            required=["owner", "message"],
            properties={
                "owner": {"type": "integer", "enum": [1, 2, 3, 4]},
                "message": {"type": "string"},
            },
        )
        schema = dict(
            type="object",
            additionalProperties=False,
            required=["text", "issues"],
            properties={
                "text": {"type": "string"},
                "issues": {"type": "array", "items": item},
            },
        )
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "hwforge_review", "strict": True, "schema": schema},
        }
        payload["messages"] = messages + [
            {
                "role": "user",
                "content": "Ответ ревьюера должен включать оба поля text и issues. Если критических ошибок нет, запиши пустой массив issues. Не копируй текст проектных документов.",
            }
        ]
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        json.dumps(payload, ensure_ascii=False).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    try:
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=150) as r:
                raw = r.read(2000000)
        except urllib.error.HTTPError as e:
            reason = {
                401: "Проверьте ключ.",
                402: "Бесплатный маршрут недоступен.",
                403: "Проверьте настройки доступа.",
                404: "Нет подходящих бесплатных провайдеров. Проверьте настройки приватности OpenRouter.",
                429: "Лимит бесплатных запросов. Повторите позже.",
            }
            raise ValueError(
                f"OpenRouter HTTP {e.code}. "
                + reason.get(e.code, "Попробуйте другую бесплатную модель.")
            ) from None
        if key.encode() in raw:
            raise ValueError("Отклонён небезопасный ответ")
        data = json.loads(raw)
        if "error" in data:
            raise ValueError("OpenRouter прервал генерацию")
        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Ответ обрезан. Сократите задание.")
        answer = json.loads(choice["message"]["content"])
        if (
            not isinstance(answer, dict)
            or not isinstance(answer.get("text"), str)
            or (reviewing and not isinstance(answer.get("issues"), list))
        ):
            raise ValueError("Модель не вернула обязательные поля JSON")
        if isinstance(answer, dict):
            answer["_usage"] = {
                "model": data.get("model", model),
                "cost": data.get("usage", {}).get("cost"),
            }
        return answer
    except (OSError, http.client.HTTPException):
        raise ValueError("Нет связи с OpenRouter") from None
    except (TypeError, KeyError, IndexError, json.JSONDecodeError):
        raise ValueError(
            "Модель не вернула JSON. Попробуйте другую бесплатную модель."
        ) from None


def request_free(key, model, messages):
    for attempt in range(2):
        try:
            return _request(key, model, messages)
        except ValueError as e:
            if attempt or not str(e).startswith(
                (
                    "Ответ обрезан",
                    "Модель не вернула",
                    "OpenRouter прервал",
                    "OpenRouter HTTP 5",
                    "Нет связи",
                )
            ):
                raise

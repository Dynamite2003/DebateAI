import json
import queue

from flask import Blueprint, request, jsonify, Response

from ..models.debate import db, Debate, AgentOutput
from ..crew.debate_crew import start_debate_thread, PRESET_LLM_OPTIONS
from ..services.debate_service import (
    create_channel,
    add_subscriber,
    remove_subscriber,
    broadcast,
)

debate_bp = Blueprint("debate", __name__)

PRESET_TOPICS = [
    {"id": 1, "topic": "AI是否会取代大部分人类工作？", "rounds": 2},
    {"id": 2, "topic": "远程办公是否应该成为未来主流工作模式？", "rounds": 2},
    {"id": 3, "topic": "社交媒体对社会的利大于弊还是弊大于利？", "rounds": 2},
    {"id": 4, "topic": "全民基本收入(UBI)是否应该在各国推行？", "rounds": 2},
    {"id": 5, "topic": "人类是否应该投资火星殖民计划？", "rounds": 2},
]


@debate_bp.route("/topics/presets", methods=["GET"])
def get_preset_topics():
    return jsonify({"topics": PRESET_TOPICS})


@debate_bp.route("/llm/options", methods=["GET"])
def get_llm_options():
    import os

    default_key = os.environ.get("AIHUBMIX_API_KEY", "")
    default_base = os.environ.get("AIHUBMIX_BASE_URL", "")
    return jsonify(
        {
            "options": PRESET_LLM_OPTIONS,
            "defaultApiKey": default_key,
            "defaultBaseUrl": default_base,
        }
    )


@debate_bp.route("/debates", methods=["POST"])
def create_debate():
    data = request.get_json()
    if not data or not data.get("topic"):
        return jsonify({"error": "辩题不能为空"}), 400

    topic = data["topic"].strip()
    rounds = min(max(int(data.get("rounds", 2)), 1), 5)
    enable_search = data.get("enable_search", True)

    pro_llm = data.get("proponent_llm", {})
    opp_llm = data.get("opponent_llm", {})
    audiences = data.get("audiences", [])

    if not pro_llm.get("model") or not pro_llm.get("apiKey"):
        return jsonify({"error": "请配置正方辩手 LLM"}), 400
    if not opp_llm.get("model") or not opp_llm.get("apiKey"):
        return jsonify({"error": "请配置反方辩手 LLM"}), 400
    if not audiences:
        return jsonify({"error": "请至少添加1位观众评委"}), 400

    config = {
        "proponent_model": pro_llm.get("model", ""),
        "proponent_api_key": pro_llm.get("apiKey", ""),
        "proponent_api_base": pro_llm.get("baseUrl", ""),
        "opponent_model": opp_llm.get("model", ""),
        "opponent_api_key": opp_llm.get("apiKey", ""),
        "opponent_api_base": opp_llm.get("baseUrl", ""),
        "enable_search": enable_search,
        "audiences": audiences,
    }

    debate = Debate(
        topic=topic,
        rounds=rounds,
        status="pending",
        proponent_llm=config["proponent_model"],
        opponent_llm=config["opponent_model"],
        proponent_api_key=config["proponent_api_key"],
        opponent_api_key=config["opponent_api_key"],
        proponent_api_base=config["proponent_api_base"],
        opponent_api_base=config["opponent_api_base"],
        enable_search=enable_search,
        audiences_json=json.dumps(audiences, ensure_ascii=False),
    )
    db.session.add(debate)
    db.session.commit()

    create_channel(debate.id)

    from flask import current_app

    app = current_app._get_current_object()

    def on_task_complete(debate_id, output_data):
        broadcast(debate_id, output_data)

    start_debate_thread(debate.id, topic, rounds, app, config, on_task_complete)

    return jsonify(debate.to_dict()), 201


@debate_bp.route("/debates", methods=["GET"])
def list_debates():
    debates = Debate.query.order_by(Debate.created_at.desc()).all()
    return jsonify({"debates": [d.to_dict() for d in debates]})


@debate_bp.route("/debates/<int:debate_id>", methods=["GET"])
def get_debate(debate_id):
    debate = Debate.query.get_or_404(debate_id)
    return jsonify(debate.to_dict())


@debate_bp.route("/stream/<int:debate_id>")
def sse_stream(debate_id):
    outputs = (
        AgentOutput.query.filter_by(debate_id=debate_id).order_by(AgentOutput.id).all()
    )
    debate = Debate.query.get(debate_id)
    if not debate:
        return jsonify({"error": "辩论不存在"}), 404

    initial_outputs = [o.to_dict() for o in outputs]
    initial_votes = [v.to_dict() for v in debate.votes]
    initial_status = debate.status

    def generate():
        q = queue.Queue()
        add_subscriber(debate_id, q)

        try:
            for output in initial_outputs:
                yield f"data: {json.dumps(output, ensure_ascii=False)}\n\n"
            for vote in initial_votes:
                yield f"data: {json.dumps({'type': 'vote', 'vote': vote}, ensure_ascii=False)}\n\n"

            if initial_status in ("completed", "failed"):
                done_event = {
                    "type": "debate_completed"
                    if initial_status == "completed"
                    else "debate_error",
                    "debate_id": debate_id,
                    "status": initial_status,
                }
                yield f"data: {json.dumps(done_event, ensure_ascii=False)}\n\n"
                return

            while True:
                try:
                    msg = q.get(timeout=60)
                    yield f"data: {msg}\n\n"
                    try:
                        parsed = json.loads(msg)
                        if parsed.get("type") in ("debate_completed", "debate_error"):
                            break
                    except (json.JSONDecodeError, AttributeError):
                        pass
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            remove_subscriber(debate_id, q)

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

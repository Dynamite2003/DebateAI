import re
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from crewai import Crew, Process, LLM

from .agents import (
    create_proponent,
    create_opponent,
    create_summarizer,
    create_voter,
    DEBATER_TOOLS,
)
from .tasks import build_debate_tasks, build_vote_task, build_summary_task

debate_threads = {}
_threads_lock = threading.Lock()

PRESET_LLM_OPTIONS = [
    {
        "id": "gpt-5.4-nano",
        "name": "GPT-5.4 Nano",
        "model": "gpt-5.4-nano",
        "base_url": "https://aihubmix.com/v1",
    },
    {
        "id": "gemini-3-flash-preview",
        "name": "Gemini 3 Flash",
        "model": "gemini-3-flash-preview",
        "base_url": "https://aihubmix.com/v1",
    },
    {
        "id": "grok-4-1-fast-reasoning",
        "name": "Grok 4.1 Fast",
        "model": "grok-4-1-fast-reasoning",
        "base_url": "https://aihubmix.com/v1",
    },
    {
        "id": "qwen3.5-plus",
        "name": "Qwen 3.5 Plus",
        "model": "qwen3.5-plus",
        "base_url": "https://aihubmix.com/v1",
    },
    {
        "id": "deepseek-v3.2-fast",
        "name": "DeepSeek V3.2",
        "model": "deepseek-v3.2-fast",
        "base_url": "https://aihubmix.com/v1",
    },
    {
        "id": "doubao-seed-2-0-mini",
        "name": "Doubao Seed 2.0",
        "model": "doubao-seed-2-0-mini",
        "base_url": "https://aihubmix.com/v1",
    },
]


def _make_llm(model, api_key, api_base):
    if not model or not api_key:
        return None
    actual_model = model
    if api_base:
        if not model.startswith("openai/"):
            actual_model = f"openai/{model}"
    return LLM(
        model=actual_model,
        api_key=api_key,
        base_url=api_base or "",
        max_completion_tokens=8192,
    )


def _parse_votes(text):
    pro = 0
    con = 0
    pro_m = re.search(r"正方[：:]\s*(\d+)\s*票", text)
    if pro_m:
        pro = int(pro_m.group(1))
    con_m = re.search(r"反方[：:]\s*(\d+)\s*票", text)
    if con_m:
        con = int(con_m.group(1))
    if pro + con != 10:
        con_m2 = re.search(r"反方[：:]\s*(\d+)", text)
        pro_m2 = re.search(r"正方[：:]\s*(\d+)", text)
        if pro_m2:
            pro = int(pro_m2.group(1))
        if con_m2:
            con = int(con_m2.group(1))
        if pro + con != 10:
            if pro > 0 and con == 0:
                con = 10 - pro
            elif con > 0 and pro == 0:
                pro = 10 - con
            else:
                pro = 5
                con = 5
    return pro, con


def _collect_debate_text(debate_id, up_to_round=None):
    from ..models.debate import db, AgentOutput

    q = AgentOutput.query.filter_by(debate_id=debate_id)
    if up_to_round is not None:
        q = q.filter(
            db.or_(
                AgentOutput.phase == "research",
                AgentOutput.round_num <= up_to_round,
            )
        )
    outputs = q.order_by(AgentOutput.id).all()

    lines = []
    for o in outputs:
        label = o.agent_name
        if o.round_num is not None:
            label += f"（第{o.round_num}轮）"
        elif o.phase == "research":
            label += "（研究阶段）"
        elif o.phase == "summary":
            label += "（总结）"
        lines.append(f"### {label}\n{o.content}\n")
    return "\n---\n".join(lines)


def _run_single_vote(
    debate_id,
    topic,
    voter_name,
    voter_llm_name,
    voter_llm,
    round_num,
    debate_text,
    app,
    on_task_complete,
):
    from ..models.debate import db, VoteRecord

    with app.app_context():
        try:
            voter_agent = create_voter(voter_name, llm=voter_llm)
            task = build_vote_task(
                voter_agent,
                voter_name,
                voter_llm_name,
                topic,
                round_num,
                debate_text,
            )
            crew = Crew(
                agents=[voter_agent],
                tasks=[task],
                process=Process.sequential,
                verbose=True,
            )
            result = crew.kickoff()
            raw = result.raw if hasattr(result, "raw") else str(result)
            pro_votes, con_votes = _parse_votes(raw)

            vote_record = VoteRecord(
                debate_id=debate_id,
                voter_name=voter_name,
                voter_llm=voter_llm_name,
                round_num=round_num,
                pro_votes=pro_votes,
                con_votes=con_votes,
                reasoning=raw,
            )
            db.session.add(vote_record)
            db.session.commit()

            if on_task_complete:
                on_task_complete(
                    debate_id,
                    {"type": "vote", "vote": vote_record.to_dict()},
                )
        except Exception:
            traceback.print_exc()


def _run_votes_parallel(
    debate_id, topic, audience_agents, round_num, debate_text, app, on_task_complete
):
    futures = []
    with ThreadPoolExecutor(max_workers=len(audience_agents)) as pool:
        for voter_agent, voter_name, voter_llm_name in audience_agents:
            f = pool.submit(
                _run_single_vote,
                debate_id,
                topic,
                voter_name,
                voter_llm_name,
                voter_agent.llm,
                round_num,
                debate_text,
                app,
                on_task_complete,
            )
            futures.append(f)
        for f in as_completed(futures):
            try:
                f.result()
            except Exception:
                traceback.print_exc()


def _run_initial_votes(debate_id, topic, audience_agents, app, on_task_complete):
    _run_votes_parallel(debate_id, topic, audience_agents, 0, "", app, on_task_complete)


def _run_round_votes(
    debate_id, topic, round_num, audience_agents, app, on_task_complete
):
    debate_text = _collect_debate_text(debate_id, up_to_round=round_num)
    _run_votes_parallel(
        debate_id,
        topic,
        audience_agents,
        round_num,
        debate_text,
        app,
        on_task_complete,
    )


def _build_vote_summary(debate_id):
    from ..models.debate import VoteRecord

    votes = (
        VoteRecord.query.filter_by(debate_id=debate_id).order_by(VoteRecord.id).all()
    )
    if not votes:
        return "暂无投票数据"

    rounds = sorted(set(v.round_num for v in votes))
    lines = []
    for r in rounds:
        label = "初始投票" if r == 0 else f"第{r}轮辩论后投票"
        round_votes = [v for v in votes if v.round_num == r]
        total_pro = sum(v.pro_votes for v in round_votes)
        total_con = sum(v.con_votes for v in round_votes)
        lines.append(f"### {label}")
        for v in round_votes:
            lines.append(
                f"- {v.voter_name}（{v.voter_llm}）：正方 {v.pro_votes} 票 / 反方 {v.con_votes} 票"
            )
        lines.append(f"**合计：正方 {total_pro} 票 / 反方 {total_con} 票**\n")

    if len(rounds) >= 2:
        initial = [v for v in votes if v.round_num == rounds[0]]
        final = [v for v in votes if v.round_num == rounds[-1]]
        init_pro = sum(v.pro_votes for v in initial)
        final_pro = sum(v.pro_votes for v in final)
        swing = final_pro - init_pro
        if swing > 0:
            lines.append(f"**票数摇摆：正方 +{swing}（辩论后获得更多支持）**")
        elif swing < 0:
            lines.append(f"**票数摇摆：反方 +{abs(swing)}（辩论后获得更多支持）**")
        else:
            lines.append("**票数摇摆：持平**")

    return "\n".join(lines)


def run_debate(debate_id, topic, rounds, app, config, on_task_complete=None):
    from ..models.debate import db, Debate, AgentOutput

    with app.app_context():
        debate = Debate.query.get(debate_id)
        if not debate:
            return

        debate.status = "running"
        db.session.commit()

        try:
            pro_llm = _make_llm(
                config["proponent_model"],
                config["proponent_api_key"],
                config["proponent_api_base"],
            )
            opp_llm = _make_llm(
                config["opponent_model"],
                config["opponent_api_key"],
                config["opponent_api_base"],
            )
            debater_tools = DEBATER_TOOLS if config.get("enable_search", True) else []

            proponent = create_proponent(llm=pro_llm, tools=debater_tools)
            opponent = create_opponent(llm=opp_llm, tools=debater_tools)
            summarizer = create_summarizer(llm=opp_llm)

            audience_agents = []
            for aud in config.get("audiences", []):
                aud_llm = _make_llm(aud["model"], aud["apiKey"], aud.get("baseUrl", ""))
                voter = create_voter(aud["name"], llm=aud_llm)
                audience_agents.append((voter, aud["name"], aud.get("model", "")))

            # Phase 1+2: Initial votes AND debate preparation run in parallel
            initial_vote_thread = threading.Thread(
                target=_run_initial_votes,
                args=(debate_id, topic, audience_agents, app, on_task_complete),
                daemon=True,
            )
            initial_vote_thread.start()

            debate_tasks, meta, all_debate_tasks = build_debate_tasks(
                proponent,
                opponent,
                topic,
                rounds,
            )

            task_meta_map = {id(m["task"]): m for m in meta}

            def task_callback(output):
                raw_text = output.raw if hasattr(output, "raw") else str(output)
                if not raw_text:
                    return

                task_obj = None
                if hasattr(output, "task") and output.task:
                    task_id = id(output.task)
                    task_obj = task_meta_map.get(task_id)
                if task_obj is None:
                    for m in meta:
                        t = m["task"]
                        if (
                            t.output
                            and hasattr(t.output, "raw")
                            and t.output.raw == raw_text
                        ):
                            task_obj = m
                            break
                if task_obj is None:
                    task_obj = {
                        "agent_name": "未知",
                        "agent_role": "unknown",
                        "phase": "unknown",
                        "round_num": None,
                    }

                agent_output = AgentOutput(
                    debate_id=debate_id,
                    agent_name=task_obj.get("agent_name", ""),
                    agent_role=task_obj.get("agent_role", ""),
                    phase=task_obj.get("phase", ""),
                    round_num=task_obj.get("round_num"),
                    content=raw_text,
                )
                db.session.add(agent_output)
                db.session.commit()
                if on_task_complete:
                    on_task_complete(debate_id, agent_output.to_dict())

            def make_step_callback(agent_label):
                def step_cb(output):
                    if on_task_complete:
                        on_task_complete(
                            debate_id,
                            {
                                "type": "step",
                                "agent": agent_label,
                                "text": str(output)[:200] if output else "",
                            },
                        )

                return step_cb

            debate_agents = [proponent, opponent]
            debate_crew = Crew(
                agents=debate_agents,
                tasks=debate_tasks,
                process=Process.sequential,
                verbose=True,
                task_callback=task_callback,
                step_callback=make_step_callback("辩论"),
            )
            debate_crew.kickoff(inputs={"topic": topic})

            # Wait for initial votes to finish (should be done by now since debate ran)
            initial_vote_thread.join(timeout=10)

            # Phase 3: Final votes in parallel (after all debate rounds)
            _run_round_votes(
                debate_id, topic, rounds, audience_agents, app, on_task_complete
            )

            # Phase 4: Summary/judge verdict (after final votes, with vote data)
            vote_summary = _build_vote_summary(debate_id)
            summary_task, summary_meta = build_summary_task(
                summarizer, topic, all_debate_tasks, vote_summary
            )

            def summary_callback(output):
                agent_output = AgentOutput(
                    debate_id=debate_id,
                    agent_name=summary_meta["agent_name"],
                    agent_role=summary_meta["agent_role"],
                    phase=summary_meta["phase"],
                    round_num=summary_meta["round_num"],
                    content=output.raw,
                )
                db.session.add(agent_output)
                db.session.commit()
                if on_task_complete:
                    on_task_complete(debate_id, agent_output.to_dict())

            summary_crew = Crew(
                agents=[summarizer],
                tasks=[summary_task],
                process=Process.sequential,
                verbose=True,
                task_callback=summary_callback,
                step_callback=make_step_callback("终局审判"),
            )
            summary_crew.kickoff()

            debate.status = "completed"
            debate.completed_at = datetime.now(timezone.utc)
            db.session.commit()

            if on_task_complete:
                on_task_complete(
                    debate_id,
                    {
                        "type": "debate_completed",
                        "debate_id": debate_id,
                        "status": "completed",
                    },
                )

        except Exception as e:
            traceback.print_exc()
            debate = Debate.query.get(debate_id)
            if debate:
                debate.status = "failed"
                db.session.commit()
            if on_task_complete:
                on_task_complete(
                    debate_id,
                    {"type": "debate_error", "debate_id": debate_id, "error": str(e)},
                )


def start_debate_thread(debate_id, topic, rounds, app, config, on_task_complete=None):
    thread = threading.Thread(
        target=run_debate,
        args=(debate_id, topic, rounds, app, config, on_task_complete),
        daemon=True,
    )
    thread.start()
    with _threads_lock:
        debate_threads[debate_id] = thread
    return thread

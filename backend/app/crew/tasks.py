from crewai import Task


def build_debate_tasks(proponent, opponent, topic, rounds):
    tasks = []
    meta = []

    # ── Research phase: pro and opp prepare ──
    research_pro = Task(
        description=(
            "辩题：{topic}\n\n"
            "你作为正方，请为捍卫这个命题准备弹药。如有需要可使用网络搜索工具获取最新数据和案例。\n"
            "- 你能打出的最有杀伤力的3个论点是什么？每个论点的数据/案例支撑是什么？\n"
            "- 对手最可能从哪些角度攻击你？你如何提前防御？\n"
            "- 这个辩题背后最深层的价值判断是什么？你如何占据道德高地？\n"
            "请用清晰的结构输出你的研究笔记。"
        ).format(topic=topic),
        expected_output="正方的辩论研究笔记，包含核心论点、支撑证据、预判反驳",
        agent=proponent,
    )
    research_opp = Task(
        description=(
            "辩题：{topic}\n\n"
            "你作为反方，请为推翻这个命题准备武器。如有需要可使用网络搜索工具获取最新数据和案例。\n"
            "- 你能打出的最有杀伤力的3个反驳论点是什么？每个论点的数据/案例支撑是什么？\n"
            "- 正方最可能提出的核心论据是什么？你如何逐一击破？\n"
            "- 这个辩题背后正方的逻辑前提是什么？你能如何釜底抽薪？\n"
            "请用清晰的结构输出你的研究笔记。"
        ).format(topic=topic),
        expected_output="反方的辩论研究笔记，包含核心反驳论点、支撑证据、拆解策略",
        agent=opponent,
    )
    tasks.extend([research_pro, research_opp])
    meta.extend(
        [
            {
                "agent_name": "正方辩手",
                "agent_role": "proponent",
                "phase": "research",
                "round_num": None,
                "task": research_pro,
            },
            {
                "agent_name": "反方辩手",
                "agent_role": "opponent",
                "phase": "research",
                "round_num": None,
                "task": research_opp,
            },
        ]
    )

    prev_pro_tasks = [research_pro]
    prev_opp_tasks = [research_opp]
    all_debate_tasks = [research_pro, research_opp]

    # ── Debate rounds: direct confrontation ──
    for r in range(1, rounds + 1):
        is_first = r == 1
        is_last = r == rounds

        if is_first:
            pro_desc = (
                "辩题：{topic}\n\n"
                "【开场陈述】这是你的第一次发言，全场的目光都在你身上。\n\n"
                "要求：\n"
                "- 开篇亮明立场，语气坚定有力，像子弹一样直击要害\n"
                "- 抛出你最核心的3个论点，每个配以最有力的证据\n"
                "- 预判对手可能的反驳，先发制人\n"
                "- 结尾要有气势，用反问句收束，给对手施压\n"
                "- 400字以内，字字珠玑"
            )
        elif is_last:
            pro_desc = (
                "辩题：{topic}\n\n"
                "【最终陈词】这是你最后的机会，必须一锤定音！\n\n"
                "你必须做到：\n"
                "- 直接引用对手在前几轮说过的原话来反驳——让他无处可逃\n"
                "- 指出对手论证体系中最大的漏洞\n"
                "- 重申你方最有力的论点，形成最后一击\n"
                "- 以一句令人难忘的结论收尾\n"
                "- 400字以内"
            )
        else:
            pro_desc = (
                "辩题：{topic}\n\n"
                "【第{round}轮反驳】对手刚刚发言完毕，轮到你反击了！\n\n"
                "关键要求——你必须：\n"
                "- **先复述对手的核心论点**，然后逐一拆解——论破它！\n"
                "- **直接引用对手原话**来反驳，让他的话成为击败他的武器\n"
                "- 补充新的论据来加强你的防线\n"
                "- 400字以内，刀刀见血"
            )

        pro_context = list(prev_pro_tasks)
        if r > 1:
            pro_context.extend(
                [t for t in all_debate_tasks if t not in prev_pro_tasks][:3]
            )

        argue_pro = Task(
            description=pro_desc.format(topic=topic, round=r),
            expected_output="正方辩论发言",
            agent=proponent,
            context=pro_context,
        )

        if is_first:
            opp_desc = (
                "辩题：{topic}\n\n"
                "【反方开场】正方刚刚发表了开场陈词，现在轮到你了！\n\n"
                "要求：\n"
                "- **先直接回应正方的核心论点**——不要自说自话，正面迎击！\n"
                "- 指出正方论证中最薄弱的环节，一击致命\n"
                "- 抛出你方最有力的3个反驳论点\n"
                "- 用类比归谬法暴露对方逻辑的荒谬之处\n"
                "- 400字以内"
            )
        elif is_last:
            opp_desc = (
                "辩题：{topic}\n\n"
                "【最终陈词】这是你最后的机会，彻底击溃对手！\n\n"
                "你必须做到：\n"
                "- 直接引用正方在前几轮说过的原话来反驳——论破他！\n"
                "- 指出正方整个论证链条中最致命的断裂点\n"
                "- 重申你方最有力的反驳，给出致命一击\n"
                "- 以一句令人难忘的结论收尾\n"
                "- 400字以内"
            )
        else:
            opp_desc = (
                "辩题：{topic}\n\n"
                "【第{round}轮反驳】正方刚刚发言完毕，现在反击！\n\n"
                "关键要求——你必须：\n"
                "- **先复述正方的核心论点**，然后逐一拆解——论破它！\n"
                "- **直接引用正方原话**来反驳\n"
                "- 提出正方没有考虑到的反面案例\n"
                "- 400字以内，招招致命"
            )

        argue_opp = Task(
            description=opp_desc.format(topic=topic, round=r),
            expected_output="反方辩论发言",
            agent=opponent,
            context=[argue_pro] + prev_opp_tasks,
        )

        round_tasks = [argue_pro, argue_opp]
        tasks.extend(round_tasks)
        all_debate_tasks.extend(round_tasks)
        meta.extend(
            [
                {
                    "agent_name": "正方辩手",
                    "agent_role": "proponent",
                    "phase": f"round_{r}",
                    "round_num": r,
                    "task": argue_pro,
                },
                {
                    "agent_name": "反方辩手",
                    "agent_role": "opponent",
                    "phase": f"round_{r}",
                    "round_num": r,
                    "task": argue_opp,
                },
            ]
        )

        prev_pro_tasks = [argue_pro]
        prev_opp_tasks = [argue_opp]

    return tasks, meta, all_debate_tasks


def build_summary_task(summarizer, topic, all_debate_tasks, vote_summary_text):
    desc = (
        "辩题：{topic}\n\n"
        "整场辩论已经结束，观众也已投完票。请你作为终局审判官，综合辩论内容和观众投票结果，给出最终裁决。\n\n"
        "## 观众投票结果\n{vote_summary}\n\n"
        "要求：\n"
        "- 逐轮回顾每个回合的交锋，指出谁占上风、关键一击是什么\n"
        "- 直接引用辩手的原话，指出哪些论证被成功「论破」了\n"
        "- 分析观众投票的变化趋势：初始投票 vs 最终投票，谁的论证打动了观众？谁失去了支持？\n"
        "- 指出整场辩论的转折点\n"
        "- 综合论证质量和投票结果，给出你的最终判断\n"
        "- 使用Markdown格式，800字以内"
    ).format(topic=topic, vote_summary=vote_summary_text)

    summary = Task(
        description=desc,
        expected_output="终局审判：逐轮分析 + 投票分析 + 最终裁决",
        agent=summarizer,
        context=all_debate_tasks,
    )
    meta = {
        "agent_name": "终局审判官",
        "agent_role": "summarizer",
        "phase": "summary",
        "round_num": None,
        "task": summary,
    }
    return summary, meta


def build_vote_task(
    voter_agent, voter_name, voter_llm_name, topic, round_num, debate_context_text
):
    if round_num == 0:
        desc = (
            "辩题：{topic}\n\n"
            "你是观众评委【{name}】，使用 {llm} 模型。\n"
            "辩论尚未开始，你没有任何参考资料。仅凭你的直觉和已有知识，就这个辩题投票。\n\n"
            "你有10票可以分配给正方和反方。请输出：\n\n"
            "**正方：X票**\n"
            "**反方：Y票**\n"
            "（X+Y必须等于10）\n\n"
            "### 投票理由\n"
            "（简述你为什么这样分配你的10票，给出你独特的个人视角）"
        ).format(topic=topic, name=voter_name, llm=voter_llm_name)
        expect = "初始投票，包含正方票数、反方票数和理由（共10票）"
    else:
        desc = (
            "辩题：{topic}\n\n"
            "你是观众评委【{name}】，使用 {llm} 模型。\n"
            "你已经观看了前{round}轮辩论。以下是辩论的完整记录：\n\n"
            "---\n{debate_context}\n---\n\n"
            "请根据以上辩论内容，重新分配你的10票。\n\n"
            "请输出：\n\n"
            "**正方：X票**\n"
            "**反方：Y票**\n"
            "（X+Y必须等于10）\n\n"
            "### 投票理由\n"
            "（说明你的票数分配理由，哪些论点打动了你，以及相比之前有什么变化、为什么变化）"
        ).format(
            topic=topic,
            name=voter_name,
            llm=voter_llm_name,
            round=round_num,
            debate_context=debate_context_text,
        )
        expect = f"第{round_num}轮辩论后的重新投票（共10票）"

    return Task(
        description=desc,
        expected_output=expect,
        agent=voter_agent,
    )

"""Static recommendation template data, grouped by page scope.

Placement follows the simulator: habits page 运动健康/生活作息, long-term
plans 学习成长 (derived habits auto-associated, cumulative stage
thresholds), tasks 工作效率, goals 财务管理 (associated 记账 habit +
cumulative milestones). Already-added filtering and closing/reopening the
recommendation area are client state; the backend serves the same list.
"""

from app.schemas.recommendations import RecommendationTemplate

_HABIT = "POST /api/habits"
_TASK = "POST /api/tasks"
_GOAL = "POST /api/v2/goals"
_LONGTERM = "POST /api/v2/plans"
_PLAN = "POST /api/plans"


def _t(**kwargs) -> RecommendationTemplate:
    return RecommendationTemplate(**kwargs)


TEMPLATES: tuple[RecommendationTemplate, ...] = (
    # --- habit / 运动健康 ---
    _t(id="habit-run", scope="habit", category="sport_health", category_label="运动健康",
       title="晨间跑步", description="每周三次，跑出好状态", icon="run", create_via=_HABIT,
       frequency={"type": "weekly", "count": 3}, habit_type="continuous",
       daily_target=3, unit="公里"),
    _t(id="habit-strength", scope="habit", category="sport_health", category_label="运动健康",
       title="力量训练", description="每周三次，练出力量感", icon="sport", create_via=_HABIT,
       frequency={"type": "weekly", "count": 3}, habit_type="one_step"),
    _t(id="habit-stretch", scope="habit", category="sport_health", category_label="运动健康",
       title="拉伸放松", description="每天十分钟，舒展身体", icon="health", create_via=_HABIT,
       frequency={"type": "daily", "count": 1}, habit_type="continuous",
       daily_target=10, unit="分钟"),
    _t(id="habit-steps", scope="habit", category="sport_health", category_label="运动健康",
       title="走满八千步", description="日常多走动，积少成多", icon="run", create_via=_HABIT,
       frequency={"type": "daily", "count": 1}, habit_type="continuous",
       daily_target=8000, unit="步"),
    # --- habit / 生活作息 ---
    _t(id="habit-early-sleep", scope="habit", category="daily_routine", category_label="生活作息",
       title="早睡", description="十一点前放下手机", icon="sleep", create_via=_HABIT,
       frequency={"type": "daily", "count": 1}, habit_type="one_step"),
    _t(id="habit-early-rise", scope="habit", category="daily_routine", category_label="生活作息",
       title="早起", description="迎着晨光开始一天", icon="rise", create_via=_HABIT,
       frequency={"type": "daily", "count": 1}, habit_type="one_step"),
    _t(id="habit-water", scope="habit", category="daily_routine", category_label="生活作息",
       title="喝水", description="每天八杯，少量多次", icon="water", create_via=_HABIT,
       frequency={"type": "daily", "count": 3}, habit_type="continuous",
       daily_target=8, unit="杯"),
    _t(id="habit-meditate", scope="habit", category="daily_routine", category_label="生活作息",
       title="冥想", description="每天十分钟，安放思绪", icon="meditate", create_via=_HABIT,
       frequency={"type": "daily", "count": 1}, habit_type="continuous",
       daily_target=10, unit="分钟"),
    # --- plan / 生活安排（计划页推荐建的是计划，不是习惯） ---
    _t(id="plan-morning", scope="plan", category="daily_plan", category_label="生活安排",
       title="晨间规划", description="早上花十分钟，把今天排顺", icon="rise", create_via=_PLAN,
       plan_time="08:00"),
    _t(id="plan-focus", scope="plan", category="daily_plan", category_label="生活安排",
       title="专注时段", description="留一段不被打扰的时间", icon="work", create_via=_PLAN,
       plan_time="09:30"),
    _t(id="plan-evening", scope="plan", category="daily_plan", category_label="生活安排",
       title="晚间整理", description="收拾桌面，也收拾心情", icon="home", create_via=_PLAN,
       plan_time="21:00"),
    # --- longterm / 学习成长 ---
    _t(id="longterm-english", scope="longterm", category="learning", category_label="学习成长",
       title="英语学习", description="单词与听力双线推进", icon="study", create_via=_LONGTERM,
       derived_habits=[
           {"title": "背单词", "icon": "read", "frequency": {"type": "daily", "count": 1},
            "habit_type": "continuous", "daily_target": 20, "unit": "个"},
           {"title": "听力练习", "icon": "music", "frequency": {"type": "weekly", "count": 5},
            "habit_type": "continuous", "daily_target": 15, "unit": "分钟"},
       ],
       stage_thresholds=[
           {"name": "累计学习 30 天", "threshold_kind": "count", "threshold_value": 30,
            "threshold_unit": "天"},
           {"name": "累计学习 60 天", "threshold_kind": "count", "threshold_value": 60,
            "threshold_unit": "天"},
       ]),
    _t(id="longterm-reading", scope="longterm", category="learning", category_label="学习成长",
       title="阅读计划", description="每天读一点，读完一本本", icon="read", create_via=_LONGTERM,
       derived_habits=[
           {"title": "每日阅读", "icon": "read", "frequency": {"type": "daily", "count": 1},
            "habit_type": "continuous", "daily_target": 20, "unit": "页"},
       ],
       stage_thresholds=[
           {"name": "累计阅读 30 天", "threshold_kind": "count", "threshold_value": 30,
            "threshold_unit": "天"},
           {"name": "累计阅读 60 天", "threshold_kind": "count", "threshold_value": 60,
            "threshold_unit": "天"},
       ]),
    _t(id="longterm-coding", scope="longterm", category="learning", category_label="学习成长",
       title="编程练习", description="隔天一练，手感常在", icon="work", create_via=_LONGTERM,
       derived_habits=[
           {"title": "刷题练习", "icon": "study", "frequency": {"type": "interval", "count": 1, "interval_days": 2},
            "habit_type": "continuous", "daily_target": 2, "unit": "题"},
       ],
       stage_thresholds=[
           {"name": "累计练习 30 天", "threshold_kind": "count", "threshold_value": 30,
            "threshold_unit": "天"},
           {"name": "累计练习 60 天", "threshold_kind": "count", "threshold_value": 60,
            "threshold_unit": "天"},
       ]),
    # --- task / 工作效率 ---
    _t(id="task-daily-plan", scope="task", category="work_efficiency", category_label="工作效率",
       title="整理今日待办", description="先理清，再动手", icon="work", create_via=_TASK,
       frequency={"type": "daily", "count": 1}, habit_type="one_step"),
    _t(id="task-weekly-review", scope="task", category="work_efficiency", category_label="工作效率",
       title="周复盘", description="回望一周，校准方向", icon="write", create_via=_TASK,
       frequency={"type": "weekly", "count": 1}, habit_type="one_step"),
    _t(id="task-inbox-zero", scope="task", category="work_efficiency", category_label="工作效率",
       title="清空收件箱", description="消息归零，心里清净", icon="home", create_via=_TASK,
       frequency={"type": "daily", "count": 2}, habit_type="one_step"),
    _t(id="task-monthly-summary", scope="task", category="work_efficiency", category_label="工作效率",
       title="月度总结", description="每月一次，沉淀经验", icon="write", create_via=_TASK,
       frequency={"type": "monthly", "count": 1}, habit_type="one_step"),
    # --- goal / 财务管理 ---
    _t(id="goal-emergency-fund", scope="goal", category="finance", category_label="财务管理",
       title="存下备用金", description="先记账，再攒钱", icon="money", create_via=_GOAL,
       associated_habits=[
           {"title": "每日记账", "icon": "money", "frequency": {"type": "daily", "count": 1},
            "habit_type": "one_step"},
       ],
       milestones=[
           {"name": "存满 1000 元", "threshold_kind": "sum", "threshold_value": 1000,
            "threshold_unit": "元"},
           {"name": "存满 5000 元", "threshold_kind": "sum", "threshold_value": 5000,
            "threshold_unit": "元"},
           {"name": "存满 10000 元", "threshold_kind": "sum", "threshold_value": 10000,
            "threshold_unit": "元"},
       ]),
    _t(id="goal-monthly-saving", scope="goal", category="finance", category_label="财务管理",
       title="每月定存", description="发薪先存，剩下的再花", icon="money", create_via=_GOAL,
       associated_habits=[
           {"title": "每日记账", "icon": "money", "frequency": {"type": "daily", "count": 1},
            "habit_type": "one_step"},
           {"title": "每周核对支出", "icon": "money",
            "frequency": {"type": "weekly", "count": 1}, "habit_type": "one_step"},
       ],
       milestones=[
           {"name": "累计定存 6 次", "threshold_kind": "count", "threshold_value": 6,
            "threshold_unit": "次"},
           {"name": "累计定存 12 次", "threshold_kind": "count", "threshold_value": 12,
            "threshold_unit": "次"},
       ]),
)


def list_templates(scope: str) -> dict:
    return {"scope": scope, "items": [t for t in TEMPLATES if t.scope == scope]}

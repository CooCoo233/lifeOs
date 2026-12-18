<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { f3Mode } from '@/config/api'
import { useAppStore } from '@/stores/app'
import { matchesQuery, splitHighlight, type SearchDoc, type SearchKind } from '@/mobile/logic'
import type { RouteLocationRaw } from 'vue-router'

const router = useRouter()
const app = useAppStore()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const query = ref('')
const scope = ref<SearchKind | 'all'>('all')
const docs = ref<SearchDoc[]>([])
const error = ref('')
const recent = ref<string[]>([])
const scopes: Array<{ id: SearchKind | 'all'; label: string }> = [
  { id: 'all', label: '全部' }, { id: 'task', label: '任务' }, { id: 'habit', label: '习惯' },
  { id: 'plan', label: '计划' }, { id: 'goal', label: '目标' }, { id: 'milestone', label: '里程碑' },
  { id: 'long-plan', label: '长期计划' },
]
try {
  const saved = JSON.parse(sessionStorage.getItem('lifeos.mobile.recent-search') || '[]') as unknown
  if (Array.isArray(saved)) recent.value = saved.filter((item): item is string => typeof item === 'string').slice(0, 8)
} catch { /* 最近搜索只在本次会话。 */ }

const milestoneGoals = ref<Record<string, string>>({})
async function load() {
  error.value = ''
  try {
    await habits.loadList()
    await Promise.allSettled([plans.loadMonth(app.today), tasks.fetchTasks(false)])
    // 系列合并：同名每日计划（重复系列的多次出现）只显示一条，注明次数与最近日期
    const series = new Map<string, { id: string; title: string; count: number; latest: string }>()
    for (const plan of plans.plans) {
      const key = plan.title.trim()
      const row = series.get(key)
      if (!row) series.set(key, { id: plan.id, title: plan.title, count: 1, latest: plan.date })
      else { row.count += 1; if (plan.date > row.latest) { row.latest = plan.date; row.id = plan.id } }
    }
    const next: SearchDoc[] = [
      ...habits.habits.map((habit) => ({ id: habit.id, kind: 'habit' as const, title: habit.name, note: habit.note || '' })),
      ...[...series.values()].map((row) => ({
        id: row.id, kind: 'plan' as const, title: row.title,
        note: row.count > 1 ? `系列 · 共 ${row.count} 次 · 最近 ${row.latest}` : '',
      })),
      ...tasks.tasks.map((task) => ({ id: task.id, kind: 'task' as const, title: task.title, note: task.note || '' })),
    ]
    if (f3Mode !== 'legacy') {
      const goalRows = await useGoalsStore().list()
      const longRows = await useLongTermPlansStore().list()
      next.push(...goalRows.map((goal) => ({ id: goal.id, kind: 'goal' as const, title: goal.name, note: goal.description || '' })))
      next.push(...longRows.map((plan) => ({ id: plan.id, kind: 'long-plan' as const, title: plan.name, note: plan.description || '' })))
      const links: Record<string, string> = {}
      for (const goal of goalRows.slice(0, 20)) {
        const rows = await useGoalsStore().milestones(goal.id)
        for (const row of rows) {
          next.push({ id: row.id, kind: 'milestone', title: row.name, note: row.description || '' })
          links[row.id] = goal.id
        }
      }
      milestoneGoals.value = links
    }
    docs.value = next
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '搜索数据没有读全' }
}
void load()
const results = computed(() => docs.value.filter((doc) => (scope.value === 'all' || doc.kind === scope.value) && (matchesQuery(doc, query.value) || pinyinMatches(doc.title, query.value) || pinyinMatches(doc.note, query.value))))
function remember() {
  const text = query.value.trim()
  if (!text) return
  recent.value = [text, ...recent.value.filter((item) => item !== text)].slice(0, 8)
  sessionStorage.setItem('lifeos.mobile.recent-search', JSON.stringify(recent.value))
}
function open(doc: SearchDoc) {
  remember()
  const to: RouteLocationRaw = doc.kind === 'habit' ? { name: 'habits', query: { edit: doc.id } }
    : doc.kind === 'plan' ? { name: 'plans', query: { edit: doc.id } }
    : doc.kind === 'task' ? { name: 'tasks', query: { edit: doc.id } }
    : doc.kind === 'goal' ? { name: 'goal-detail', params: { id: doc.id } }
    : doc.kind === 'long-plan' ? { name: 'long-term-plans', query: { edit: doc.id } }
    : { name: 'goal-detail', params: { id: milestoneGoals.value[doc.id] || doc.id }, query: { milestone: doc.id } }
  void router.push(to)
}
const kindLabel: Record<SearchKind, string> = { task: '任务', habit: '习惯', plan: '计划', goal: '目标', milestone: '里程碑', 'long-plan': '长期计划' }
/* 以下为纯展示派生：分组结果、清空最近搜索与行图标。 */
const groupOrder: SearchKind[] = ['task', 'habit', 'plan', 'goal', 'milestone', 'long-plan']
const grouped = computed(() => groupOrder
  .map((kind) => ({ kind, label: kindLabel[kind], items: results.value.filter((doc) => doc.kind === kind) }))
  .filter((group) => group.items.length))
const tones: Record<SearchKind, string> = { task: 'b', habit: 'g', plan: 'a', goal: 'a', milestone: 'g', 'long-plan': 'b' }
const icons: Record<SearchKind, string> = {
  task: 'M4 6.5h16M4 12h16M4 17.5h10',
  habit: 'm5 12.5 4.5 4.5L19 7.5',
  plan: 'M12 7v5l3.5 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18Z',
  goal: 'M12 20a8 8 0 1 1 0-16 8 8 0 0 1 0 16Zm0-4.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7Z',
  milestone: 'M5 21V4m0 1h11l-2.5 3.5L16 12H5',
  'long-plan': 'M5 19V6a2 2 0 0 1 2-2h4v15H7a2 2 0 0 1-2-2Zm14 0V6a2 2 0 0 0-2-2h-4v15h4a2 2 0 0 0 2-2Z',
}

/* ---- 拼音搜索（不加依赖）：手写常用字拼音映射，覆盖种子词与常见习惯/生活词 ----
 * 全拼与首字母都可匹配（如 paobu / pb 找「跑步」）；映射外汉字只按原文匹配。
 * 多音字给多个读音，组合数封顶，避免长标题爆炸。 */
const PINYIN_GROUPS: Record<string, string> = {
  a: '啊阿', ai: '爱挨矮艾碍', an: '安按案暗岸', ang: '昂', ao: '奥傲熬',
  ba: '把八吧爸拔巴', bai: '百白摆败拜', ban: '半办班版伴搬板', bang: '帮棒榜绑', bao: '报包保宝饱抱暴薄', bei: '被备背北倍杯悲碑辈', ben: '本奔笨', beng: '崩蹦', bi: '比必笔闭避币毕鼻壁臂逼', bian: '变边便编遍辩', biao: '表标', bie: '别', bin: '宾滨', bing: '并病冰兵饼', bo: '播博波薄伯勃驳', bu: '不步部布补捕',
  ca: '擦', cai: '才菜财材裁彩采', can: '参餐残灿', cang: '藏仓苍', cao: '草操曹槽', ce: '测策侧册', cen: '岑', ceng: '层曾蹭', cha: '查茶差插察叉', chai: '拆柴', chan: '产缠禅铲', chang: '长常场唱厂畅尝肠偿', chao: '超朝潮吵炒抄', che: '车彻撤扯', chen: '晨陈沉尘衬辰', cheng: '撑成程城称承乘诚惩橙', chi: '吃持迟池尺赤翅齿痴', chong: '重冲宠虫崇', chou: '抽丑臭仇愁筹', chu: '出处除初楚触储厨础', chuai: '揣', chuan: '传船穿串喘', chuang: '创窗床闯', chui: '吹垂锤', chun: '春纯唇醇', chuo: '戳绰', ci: '次此词辞磁刺慈', cong: '从聪丛葱匆', cou: '凑', cu: '粗促醋簇', cuan: '窜篡', cui: '催脆翠粹摧', cun: '村存寸', cuo: '错措搓挫',
  da: '大打达答搭', dai: '带代待戴袋贷呆逮', dan: '但单担淡蛋胆诞旦', dang: '当党档挡荡', dao: '到道导倒岛刀盗蹈', de: '的得德', deng: '等灯登瞪凳邓', di: '地第低底弟递敌迪抵滴', dian: '点电店典垫淀殿颠', diao: '调掉钓吊雕', die: '跌叠碟爹', ding: '定顶订丁钉盯', diu: '丢', dong: '东动冬懂洞冻栋董', dou: '都斗豆抖逗兜', du: '读度独毒堵赌杜渡肚督', duan: '段断短端锻', dui: '对队堆兑', dun: '顿蹲盾钝炖', duo: '多夺躲朵惰堕',
  e: '额饿恶鹅俄', en: '恩', er: '二而耳儿尔',
  fa: '发法罚乏伐', fan: '反饭翻范烦凡返犯泛', fang: '方放房防访仿芳妨', fei: '非飞费肥肺废沸啡', fen: '分份纷奋粉愤氛坟', feng: '风封丰峰锋逢缝疯奉凤', fo: '佛', fou: '否', fu: '俯肤复服福负付附富父妇扶符浮幅腹辅腐赴赋',
  ga: '嘎', gai: '该改盖概钙', gan: '干感赶敢甘肝竿', gang: '刚钢港岗纲杠', gao: '高告搞稿糕膏', ge: '个各格歌哥革隔割葛阁', gei: '给', gen: '跟根', geng: '更耕耿', gong: '工公共功攻宫恭巩贡', gou: '够构购狗沟勾钩', gu: '古故顾骨鼓谷孤姑固估股雇', gua: '挂刮瓜寡', guai: '怪乖拐', guan: '管关观馆官惯贯冠罐', guang: '光广逛', gui: '归规贵桂鬼轨柜跪瑰', gun: '滚棍', guo: '过国果锅郭裹',
  ha: '哈', hai: '还海害孩咳', han: '汉含寒喊汗韩旱憾', hang: '行航杭', hao: '好号毫耗豪浩郝', he: '和何合喝河核荷贺盒禾鹤', hei: '黑嘿', hen: '很恨痕狠', heng: '横衡恒哼', hong: '红洪宏轰鸿虹烘', hou: '后候厚猴喉吼', hu: '护户湖胡互呼虎乎壶糊弧', hua: '话花化划华画滑哗', huai: '坏怀槐徊', huan: '换环欢缓幻患唤焕', huang: '黄皇荒慌晃煌', hui: '会回汇惠辉慧挥灰恢毁悔晦', hun: '婚混魂昏浑', huo: '活火或获货祸惑霍豁',
  ji: '几记机计集急级即极继季纪技际基积激鸡迹寄寂绩籍肌饥脊', jia: '伽家加假价架甲驾夹佳嘉贾', jian: '减见间建件简检健渐坚键肩监煎箭荐贱践剑', jiang: '将讲江奖降蒋浆僵疆酱', jiao: '教交叫角脚觉焦浇缴娇嚼胶骄', jie: '接节结界解街阶洁杰借介戒竭捷劫', jin: '今进近金仅紧尽禁劲筋津锦谨晋', jing: '经精静境景警净敬竟镜径晶睛颈竞荆', jiong: '窘炯', jiu: '灸就九久酒救旧究纠舅臼', ju: '据具局举句聚居巨距拒俱剧菊惧驹', juan: '卷捐倦娟绢', jue: '决绝觉掘爵诀倔', jun: '军均君俊菌峻骏',
  ka: '卡咖喀', kai: '开凯慨楷', kan: '看刊砍堪坎', kang: '康抗扛炕', kao: '考靠烤拷', ke: '可科课客克刻渴咳壳柯颗', ken: '肯啃恳垦', keng: '坑吭', kong: '空孔控恐', kou: '口扣寇抠', ku: '苦库哭酷裤枯窟', kua: '跨夸垮挎', kuai: '快块筷侩', kuan: '宽款', kuang: '况狂框矿旷筐', kui: '亏愧溃葵魁窥馈', kun: '困昆捆坤', kuo: '扩阔廓',
  la: '拉啦辣蜡腊', lai: '来赖莱', lan: '蓝兰懒烂览拦篮澜滥', lang: '浪郎朗廊狼琅', lao: '老劳牢捞姥佬', le: '了乐勒', lei: '类累泪雷垒磊蕾擂', leng: '冷愣棱', li: '里力理立例利历离礼李励厉粒璃梨黎丽莉俐', lian: '连联练恋脸廉莲链怜帘敛', liang: '两量亮良凉梁粮辆谅晾', liao: '了聊料疗辽撩瞭', lie: '列烈裂猎劣', lin: '林临邻淋琳磷麟凛', ling: '零灵领另龄铃凌玲岭陵', liu: '六留流刘柳溜瘤榴硫', long: '龙隆笼聋拢陇', lou: '楼漏陋搂篓', lu: '路录陆露卢炉芦鲁碌麓', lv: '绿率旅虑律吕滤铝屡', luan: '乱卵峦', lue: '略掠', lun: '论轮伦沦', luo: '落罗络洛逻螺萝裸',
  ma: '吗马妈码骂麻玛蚂', mai: '买卖麦迈埋脉', man: '满慢漫曼蛮馒蔓', mang: '忙盲芒茫莽', mao: '毛帽猫冒贸茂矛茅锚', me: '么', mei: '每美没妹梅媒眉煤霉魅枚', men: '们门闷们', meng: '梦蒙猛盟萌孟朦', mi: '米密秘迷弥蜜谜觅眯', mian: '面免眠棉勉缅', miao: '秒苗妙描瞄庙缈', mie: '灭蔑咩', min: '民敏闽皿悯', ming: '明名命鸣铭冥茗', miu: '谬', mo: '模默磨摩末莫墨摸魔膜抹陌', mou: '某谋牟眸', mu: '目木母幕慕牧墓穆募姆暮',
  na: '那拿哪纳钠娜', nai: '奶耐乃奈', nan: '南男难楠', nang: '囊', nao: '脑闹恼挠瑙', ne: '呢', nei: '内', nen: '嫩', neng: '能', ni: '你呢泥逆尼拟腻倪霓', nian: '年念粘碾撵捻', niang: '娘酿', niao: '鸟尿袅', nie: '捏聂孽镍', nin: '您', ning: '宁凝拧柠泞', niu: '牛扭纽钮妞', nong: '农弄浓脓侬', nu: '努怒奴', nv: '女', nuan: '暖', nue: '虐疟', nuo: '诺挪懦糯',
  ou: '偶欧鸥殴呕',
  pa: '怕爬帕趴啪', pai: '排拍派牌徘湃', pan: '判盘盼攀潘畔叛', pang: '旁胖庞膀磅', pao: '跑泡炮抛袍咆', pei: '配陪培赔佩裴沛', pen: '盆喷', peng: '朋碰棚鹏蓬彭膨澎', pi: '批皮疲披辟脾啤匹僻屁', pian: '片偏篇骗翩', piao: '票漂飘瓢嫖', pie: '撇瞥', pin: '品拼频贫聘嫔', ping: '平评瓶屏乒萍坪凭苹', po: '破坡泼婆迫颇泊魄', pou: '剖', pu: '普铺扑蒲朴谱瀑葡菩浦',
  qi: '起期七气其奇器企齐骑棋启弃妻欺汽泣祈旗岂戚漆', qia: '恰掐洽', qian: '前千钱签浅欠潜迁谦牵铅乾遣', qiang: '强墙抢枪腔蔷羌', qiao: '桥巧敲瞧悄俏乔窍翘', qie: '切且怯窃茄妾', qin: '亲勤琴寝秦擒禽钦侵', qing: '清情请青轻庆晴倾卿擎氢', qiong: '穷琼穹', qiu: '求秋球丘邱囚酋', qu: '去取区曲趣趋驱屈渠娶', quan: '全权圈泉券拳劝诠颧', que: '却确缺雀瘸鹊', qun: '群裙',
  ran: '然燃染冉', rang: '让嚷壤攘', rao: '绕饶扰娆', re: '热惹', ren: '人认任仁忍韧刃妊纫', reng: '仍扔', ri: '日', rong: '容荣融绒蓉熔溶戎', rou: '肉柔揉糅', ru: '如入儒乳辱汝茹蠕', ruan: '软阮', rui: '瑞锐睿蕊芮', run: '润闰', ruo: '若弱偌',
  sa: '撒洒萨', sai: '赛塞腮鳃', san: '三散伞叁', sang: '桑嗓丧', sao: '扫嫂骚梢臊', se: '色涩瑟', sen: '森', seng: '僧', sha: '痧沙杀傻啥纱莎煞筛', shai: '晒筛', shan: '山善删闪衫扇擅杉珊膳汕', shang: '上商伤赏尚裳晌', shao: '少烧绍稍勺哨邵韶', she: '社设舍射蛇舌涉奢赦摄', shen: '身深神审申伸沈慎肾甚渗绅', sheng: '生声胜升盛省圣绳剩牲笙', shi: '是时事十实使式试市师识史失始示诗室适释湿石施尸蚀匙誓逝', shou: '手受收守首授售瘦寿兽', shu: '书数树输属熟术述舒束暑鼠薯蔬梳淑赎蜀', shua: '刷耍', shuai: '率摔帅衰甩', shuan: '栓拴涮', shuang: '双爽霜孀', shui: '水睡税谁', shun: '顺瞬舜吮', shuo: '说硕朔烁', si: '四思死司私丝似寺撕肆嗣饲', song: '送松宋颂诵耸怂', sou: '搜艘嗽叟馊', su: '速素宿苏俗诉肃酥粟溯', suan: '算酸蒜', sui: '随岁碎虽遂隧穗绥髓', sun: '孙损笋榫', suo: '所缩锁索梭唆琐',
  ta: '他她它塔踏塌拓', tai: '太台态泰抬胎汰苔', tan: '谈探弹坦叹贪摊滩坛潭毯谭', tang: '堂唐糖躺汤烫趟塘棠膛', tao: '套讨桃逃淘陶掏涛萄', te: '特忒', teng: '疼腾藤誊', ti: '提体题替踢梯剃蹄啼惕', tian: '天田甜填添舔腆', tiao: '条调跳挑眺迢', tie: '贴铁帖', ting: '听停庭挺厅亭廷霆', tong: '同通痛统童铜筒桐桶捅瞳', tou: '头投透偷', tu: '图土突途涂兔屠凸秃', tuan: '团湍', tui: '推退腿褪颓', tun: '吞屯臀囤', tuo: '拖托脱妥拓驼陀唾',
  wa: '哇挖娃袜蛙洼', wai: '外歪', wan: '万完晚碗弯湾玩腕挽婉宛丸', wang: '王往望忘网旺亡汪妄枉', wei: '为位未维围微威味胃违伟尾谓慰魏薇畏蔚苇纬', wen: '问文闻稳温纹吻蚊雯', weng: '翁瓮嗡', wo: '我握窝卧沃蜗涡', wu: '无五物务误屋舞武悟雾吴吾勿伍污乌巫呜',
  xi: '西系习喜细息希洗席惜夕吸稀溪熙悉膝锡晰嬉', xia: '下夏吓峡霞侠辖瞎虾匣', xian: '先现线限显鲜险献县闲贤仙纤咸衔陷羡弦', xiang: '想向相香乡项象享详响箱湘翔祥镶', xiao: '小笑效校消晓肖销萧潇啸宵淆', xie: '写谢协些鞋携斜卸泄歇械蟹屑邪谐', xin: '心新信辛欣薪馨芯鑫锌', xing: '行星性兴形醒幸型姓刑杏腥惺', xiong: '兄雄熊胸凶汹匈', xiu: '修休秀袖羞绣锈嗅朽', xu: '需续许序虚叙绪蓄旭徐嘘婿絮', xuan: '选宣旋悬玄轩喧绚眩', xue: '学雪血穴靴薛谑', xun: '寻训讯询巡循迅逊熏勋荀',
  ya: '呀压牙雅亚押芽涯鸦哑讶', yan: '眼言研严验演沿盐烟延颜厌宴咽彦焰雁燕谚岩檐', yang: '样阳养杨扬仰洋氧痒漾央鸯', yao: '要药摇邀腰遥咬姚窑谣耀钥', ye: '也业夜叶爷野液页耶冶椰曳', yi: '一以已意医易移议艺亿忆衣依宜椅疑遗役疫亦异毅翼译溢益谊抑逸怡倚矣乙', yin: '因音引印银隐饮阴殷姻吟淫尹瘾', ying: '应影英营迎赢硬映婴鹰樱莹萤颖蝇', yo: '哟', yong: '用永勇拥涌泳咏雍庸佣踊', you: '有又由友右优游油幼尤邮诱悠忧幽犹酉柚', yu: '瑜于与育语预玉遇余鱼雨域欲愈寓誉羽愉渔愚舆宇芋喻浴狱裕豫吁屿禹', yuan: '元远原愿员圆源院缘怨袁援渊冤猿', yue: '月越约阅乐跃岳悦粤钥', yun: '运云匀孕韵蕴允耘芸陨',
  za: '杂砸咋', zai: '在再载灾栽宰哉', zan: '赞咱暂攒簪', zang: '脏葬藏赃', zao: '早造遭燥澡灶枣躁藻凿', ze: '则责择泽贼', zei: '贼', zen: '怎谮', zeng: '增赠憎曾综', zha: '炸扎渣眨闸栅榨诈', zhai: '宅摘窄斋寨债', zhan: '战站展占斩粘盏崭栈绽湛', zhang: '张章长涨掌账仗障彰樟杖', zhao: '找照招朝赵召兆罩沼肇', zhe: '这着者折哲遮浙辙蔗蛰', zhen: '真阵针镇震振珍诊侦枕斟贞甄臻', zheng: '正证整争政挣征郑症蒸睁筝铮', zhi: '脂之知只直指至制质治致置值职止志智纸支枝织执秩掷痔滞殖侄窒', zhong: '中重种终钟众忠肿仲衷冢盅', zhou: '周州洲皱粥轴宙骤咒肘帚', zhu: '主住注助著祝猪朱煮筑珠柱驻竹烛嘱瞩蛛株铸蛀', zhua: '抓爪', zhuai: '拽', zhuan: '转专传赚撰砖篆', zhuang: '装状壮撞庄妆桩幢', zhui: '追坠缀锥赘', zhun: '准谆', zhuo: '桌捉着卓拙灼茁酌啄', zi: '自子字资姿紫滋仔籽梓咨兹', zong: '总宗纵踪综棕鬃', zou: '走奏揍邹', zu: '组足族祖阻租卒诅', zuan: '钻攥纂', zui: '最嘴罪醉', zun: '尊遵樽', zuo: '做作左坐座昨琢佐',
}
const POLYPHONIC: Record<string, string[]> = {
  行: ['xing', 'hang'], 长: ['chang', 'zhang'], 重: ['zhong', 'chong'], 乐: ['le', 'yue'],
  还: ['hai', 'huan'], 都: ['dou', 'du'], 着: ['zhe', 'zhao', 'zhuo'], 觉: ['jue', 'jiao'],
  调: ['tiao', 'diao'], 背: ['bei'], 数: ['shu'], 量: ['liang'], 率: ['lv', 'shuai'],
  藏: ['cang', 'zang'], 曾: ['ceng', 'zeng'], 朝: ['chao', 'zhao'], 传: ['chuan', 'zhuan'],
  得: ['de', 'dei'], 为: ['wei'], 发: ['fa'], 干: ['gan'], 便: ['bian', 'pian'],
  读: ['du'], 骑: ['qi'], 喝: ['he'], 薄: ['bao', 'bo'], 钥: ['yao', 'yue'], 载: ['zai'],
}
const CHAR_PINYIN = new Map<string, string[]>()
for (const [syllable, chars] of Object.entries(PINYIN_GROUPS)) {
  for (const char of chars) if (!CHAR_PINYIN.has(char)) CHAR_PINYIN.set(char, [syllable])
}
for (const [char, syllables] of Object.entries(POLYPHONIC)) CHAR_PINYIN.set(char, syllables)
function syllablesOf(text: string): string[][] {
  return [...text].map((char) => CHAR_PINYIN.get(char) ?? (/[a-z0-9]/i.test(char) ? [char.toLocaleLowerCase()] : []))
}
function pinyinVariants(text: string, initials: boolean): string[] {
  let variants = ['']
  for (const options of syllablesOf(text)) {
    if (!options.length) continue
    const next: string[] = []
    for (const base of variants) for (const option of options) next.push(base + (initials ? option[0] : option))
    variants = [...new Set(next)].slice(0, 64)
  }
  return variants
}
function pinyinMatches(text: string, query: string): boolean {
  const needle = query.trim().toLocaleLowerCase().replace(/[\s']/g, '')
  if (!needle || !/^[a-z0-9]+$/.test(needle) || !text) return false
  return pinyinVariants(text, false).some((value) => value.includes(needle))
    || pinyinVariants(text, true).some((value) => value.includes(needle))
}
function highlightParts(text: string, query: string): Array<{ text: string; hit: boolean }> {
  const literal = splitHighlight(text, query)
  if (literal.some((part) => part.hit)) return literal
  const needle = query.trim().toLocaleLowerCase().replace(/[\s']/g, '')
  if (!/^[a-z0-9]+$/.test(needle)) return literal
  // 按首字母或全拼的命中位置反推到汉字下标，高亮对应汉字
  const chars = [...text]
  const options = syllablesOf(text)
  for (const initials of [true, false]) {
    const spans: Array<{ start: number; end: number; char: number }> = []
    let joined = ''
    options.forEach((opts, index) => {
      if (!opts.length) return
      const piece = initials ? opts[0][0] : opts[0]
      spans.push({ start: joined.length, end: joined.length + piece.length, char: index })
      joined += piece
    })
    const at = joined.indexOf(needle)
    if (at < 0) continue
    const hit = new Set(spans.filter((span) => span.end > at && span.start < at + needle.length).map((span) => span.char))
    if (!hit.size) continue
    const parts: Array<{ text: string; hit: boolean }> = []
    chars.forEach((char, index) => {
      const flag = hit.has(index)
      const last = parts[parts.length - 1]
      if (last && last.hit === flag) last.text += char
      else parts.push({ text: char, hit: flag })
    })
    return parts
  }
  return literal
}

function clearRecent() {
  recent.value = []
  try { sessionStorage.removeItem('lifeos.mobile.recent-search') } catch { /* 最近搜索只在本次会话。 */ }
}
const input = ref<HTMLInputElement>()
onMounted(() => input.value?.focus())
</script>

<template>
  <div data-testid="mobile-search">
    <div class="search-top">
      <div class="search-head">
        <button class="m-back" type="button" aria-label="返回" @click="router.back()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
        </button>
        <label class="search-box">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
          <input ref="input" v-model="query" type="search" placeholder="搜索任务、习惯、计划…支持拼音" autocomplete="off" enterkeyhint="search" aria-label="全局搜索">
          <button v-if="query" class="search-clear" type="button" aria-label="清空搜索" @click="query = ''">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
          </button>
        </label>
      </div>
      <div class="search-scopes" role="group" aria-label="搜索范围">
        <button
          v-for="item in scopes"
          :key="item.id"
          class="search-scope"
          :class="{ sel: scope === item.id, wide: item.id === 'milestone' || item.id === 'long-plan' }"
          type="button"
          :aria-pressed="scope === item.id"
          @click="scope = item.id"
        >{{ item.label }}</button>
      </div>
    </div>
    <div class="search-body">
      <p v-if="error" class="m-error">{{ error }}</p>
      <template v-else-if="!query">
        <template v-if="recent.length">
          <div class="group-head">
            <h2>最近搜索</h2>
            <button class="search-recents-clear" type="button" @click="clearRecent">清空</button>
          </div>
          <div class="m-card m-rows">
            <button v-for="item in recent" :key="item" class="recent-row" type="button" @click="query = item">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.7 8.4A8.5 8.5 0 1 1 3.6 13M12 8v4.5l3 1.8" /></svg>
              <span>{{ item }}</span>
            </button>
          </div>
        </template>
        <section v-else class="m-card state-empty">
          <span class="state-empty-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
          </span>
          <h2>想找什么？</h2>
          <p>输入关键词或拼音，任务、习惯、计划、目标、里程碑和长期计划一起找。</p>
        </section>
      </template>
      <section v-else-if="!results.length" class="m-card state-empty">
        <span class="state-empty-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
        </span>
        <h2>没找到相关内容</h2>
        <p>没有找到「{{ query.trim() }}」。{{ scope === 'all' ? '换个关键词试试。' : '换个关键词，或者把范围放宽到全部。' }}只搜索这台设备已经读到的标题和备注。</p>
      </section>
      <template v-else>
        <template v-for="group in grouped" :key="group.kind">
          <div class="group-head">
            <h2>{{ group.label }}</h2>
            <span class="count-pill">{{ group.items.length }}</span>
          </div>
          <div class="m-card m-rows">
            <button v-for="doc in group.items" :key="doc.kind + doc.id" class="result-row" type="button" @click="open(doc)">
              <span class="tile" :class="`tone-${tones[doc.kind]}`" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="icons[doc.kind]" /></svg>
              </span>
              <span class="result-main">
                <span class="result-title"><template v-for="(part, index) in highlightParts(doc.title, query)" :key="index"><mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></span>
                <span v-if="doc.note" class="result-note"><template v-for="(part, index) in highlightParts(doc.note, query)" :key="`n${index}`"><mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></span>
                <span class="result-meta">{{ kindLabel[doc.kind] }}</span>
              </span>
              <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
            </button>
          </div>
        </template>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* 全局搜索：吸顶返回+搜索框+范围胶囊，结果按类型分组高亮（原型 .search-* 取值） */
.search-top {
  position: sticky; top: -6px; z-index: 5;
  margin: 0 -18px; padding: 8px 18px 12px; background: var(--bg);
}
.search-head { display: flex; align-items: center; gap: 10px; }
.search-box {
  display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; height: 46px;
  padding: 0 8px 0 15px;
  border: 1.5px solid var(--line); border-radius: 999px;
  background: var(--card); box-shadow: var(--shadow);
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.search-box:focus-within { border-color: var(--primary); box-shadow: 0 0 0 3px var(--primary-soft); }
.search-box > svg { width: 19px; height: 19px; flex: none; color: var(--ink-3); }
.search-box input {
  flex: 1; min-width: 0; height: 100%; padding: 0;
  border: 0; outline: none; background: none;
  color: var(--ink); font-size: 15.5px;
}
.search-box input::placeholder { color: var(--ink-3); }
.search-box input::-webkit-search-cancel-button { display: none; }
.search-clear {
  display: grid; width: 30px; height: 30px; min-height: 30px; flex: none; place-items: center;
  border-radius: 50%; background: var(--surface-2); color: var(--ink-2);
}
.search-clear svg { width: 14px; height: 14px; stroke-width: 2.2; }
.search-scopes { display: flex; gap: 6px; margin-top: 12px; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
.search-scopes::-webkit-scrollbar { display: none; }
.search-scope { flex: none; padding: 0 14px; }
.search-scope {
  flex: 1; height: 38px; min-height: 38px; padding: 0 2px;
  border: 1px solid var(--line); border-radius: 999px;
  background: var(--card); color: var(--ink-2);
  font-size: 13px; font-weight: 600; white-space: nowrap;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.search-scope.wide { padding: 0 16px; }
.search-scope.sel {
  border-color: var(--primary); background: var(--primary); color: var(--on-primary);
  font-weight: 700; box-shadow: var(--seg-shadow);
}
.search-scope:focus-visible { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px var(--primary-soft); }

.group-head { display: flex; align-items: center; gap: 8px; margin: 23px 4px 10px; }
.search-body > .group-head:first-child { margin-top: 14px; }
.group-head h2 { font-size: 16.5px; font-weight: 700; }
.count-pill {
  padding: 2px 8px; border-radius: 999px;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums;
}
.search-recents-clear {
  flex: none; min-height: 34px; margin-left: auto; padding: 6px 2px;
  color: var(--ink-2); font-size: 12.5px; font-weight: 600;
}
.recent-row {
  display: flex; align-items: center; gap: 12px; width: 100%; min-height: 52px;
  padding: 13px 16px; font-size: 15px; font-weight: 600; text-align: left;
  transition: background 0.15s ease;
}
.recent-row + .recent-row { border-top: 1px solid var(--surface-2); }
.recent-row:active { background: var(--done); }
.recent-row svg { width: 18px; height: 18px; flex: none; color: var(--ink-3); }
.recent-row span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.result-row {
  display: flex; align-items: center; gap: 12px; width: 100%; min-height: 70px;
  padding: 12px 14px 12px 16px; text-align: left;
  transition: background 0.15s ease;
}
.result-row + .result-row { border-top: 1px solid var(--surface-2); }
.result-row:active { background: var(--done); }
.tile { display: grid; width: 44px; height: 44px; flex: none; place-items: center; border-radius: 50%; }
.tile svg { width: 22px; height: 22px; }
.tone-g { background: var(--primary-soft); color: var(--primary); }
.tone-b { background: var(--tile-blue); color: var(--blue); }
.tone-a { background: var(--tile-amber); color: var(--amber); }
.result-main { display: block; flex: 1; min-width: 0; }
.result-title { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.38; overflow-wrap: anywhere; }
.result-note { display: block; margin-top: 3px; color: var(--ink-2); font-size: 12.5px; line-height: 1.55; overflow-wrap: anywhere; }
.result-meta { display: block; margin-top: 4px; color: var(--ink-2); font-size: 12px; line-height: 1.5; }
.result-row .chev { width: 17px; height: 17px; flex: none; color: var(--ink-3); }
.search-body mark {
  padding: 0 1.5px; border-radius: 4px;
  background: color-mix(in srgb, var(--primary) 27%, var(--card));
  color: inherit; font-weight: 800;
  -webkit-box-decoration-break: clone; box-decoration-break: clone;
}

.state-empty { margin-top: 18px; padding: 28px 22px 27px; text-align: center; }
.state-empty-icon {
  display: grid; width: 64px; height: 64px; margin: 0 auto 13px; place-items: center;
  border: 1px solid var(--primary-soft-border); border-radius: 50%;
  background: var(--primary-soft); color: var(--primary);
}
.state-empty-icon svg { width: 31px; height: 31px; }
.state-empty h2 { font-size: 17px; line-height: 1.35; }
.state-empty p { max-width: 272px; margin: 7px auto 0; color: var(--ink-2); font-size: 13.5px; line-height: 1.75; }

@media (prefers-reduced-motion: reduce) {
  .search-box, .search-scope, .recent-row, .result-row { transition: none; }
}
</style>

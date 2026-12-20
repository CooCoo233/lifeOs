/* 拼音匹配：常用字映射（与手机版同一份），全拼与首字母均可。 */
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

export { pinyinMatches }

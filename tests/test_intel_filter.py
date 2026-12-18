from backend import intel_filter


def keep(title, summary='', source='', section='', models=None):
    return intel_filter.verdict(title, summary, source, section, models)


def test_zoo_and_city_news_are_rejected():
    zoo = keep('巴西动物园欢呼 Spix 金刚鹦鹉雏鸟的诞生，推动物种恢复', source='straitstimes', section='地区局势')
    assert zoo['keep'] is False and zoo['reason'] == 'noise'
    stock = keep('周四晚间，首尔股市走低。早上谈科技损失', source='韩联社')
    assert stock['keep'] is False
    weather = keep('受台风影响，沿海地区发布暴雨预警', source='abc_au')
    assert weather['keep'] is False


def test_military_headlines_are_kept():
    missile = keep('俄军使用匕首高超声速导弹打击乌克兰机场', source='俄罗斯卫星通讯社')
    assert missile['keep'] is True and missile['reason'] == 'military'
    ship = keep('US Navy destroyer arrives in the Baltic', source='navaltoday')
    assert ship['keep'] is True
    conflict = keep('Russian attacks kill one, injures eight in Kharkiv region', source='liveuamap_com_gnews')
    assert conflict['keep'] is True


def test_dedicated_sources_pass_without_strong_terms():
    decision = keep('Pentagon holds weekly press briefing', source='defense.gov')
    assert decision['keep'] is True and decision['matched']['tier'] == 'dedicated'
    other = keep('Weekly press briefing transcript', source='straitstimes')
    assert other['keep'] is False


def test_model_tags_boost_recall_but_not_over_noise():
    tagged = keep('New contract signed for coastal patrol fleet', source='yonhap', models=['Patriot'])
    assert tagged['keep'] is True and tagged['reason'] == 'model_tag'
    noisy = keep('动物园里展出新型号玩具与纪念品', source='straitstimes', models=['Patriot'])
    assert noisy['keep'] is False


def test_space_and_context_terms_reach_threshold():
    space = keep('How AI is pushing satellites to evolve', source='spacedaily', section='航天')
    assert space['keep'] is True
    context = keep('边境安全与联盟制裁同时收紧', source='rfi')
    assert context['keep'] is True

def test_reply_prefix_is_rejected_even_with_military_words():
    decision = keep('RE: exclusive video of Ukrainian soldiers pulling export-controlled weapons', source='mstdn.social')
    assert decision['keep'] is False and decision['reason'] == 'junk'
    normal = keep('Ukrainian soldiers destroy two Russian radars', source='militarnyi')
    assert normal['keep'] is True


def test_space_domain_sources_and_terms_are_kept():
    """太空域稿件的召回：语义专指词与垂类源都应放行，卫星电视类噪声仍拒收。"""
    debris = keep('LeoLabs to expand debris-tracking radar network in the Pacific', source='leolabs')
    assert debris['keep'] is True and debris['matched']['tier'] == 'dedicated'
    ssa = keep('商业太空态势服务与在轨目标编目合同签署', source='spacenews')
    assert ssa['keep'] is True and ssa['reason'] == 'military'
    launch = keep('火箭发射场完成改造，运载火箭发射节奏提升', source='中国航天报', section='航天')
    assert launch['keep'] is True
    jamming = keep('卫星通信干扰事件增加，抗干扰载荷需求上升', source='c4isrnet')
    assert jamming['keep'] is True
    tv = keep('卫星电视接收机维护手册与天线安装角度', source='straitstimes')
    assert tv['keep'] is False


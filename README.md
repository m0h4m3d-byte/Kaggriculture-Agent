# Kaggriculture Agent: وكيل مزرعة لمنافسة محاكاة على Kaggle · Kaggriculture Agent: a farm agent for a Kaggle simulation competition

[العربية](#arabic) · [English](#english)

---

<a id="arabic" name="arabic"></a>
## العربية

وكيل يلعب Kaggriculture، منافسة محاكاة على Kaggle يدير فيها لاعبان مزرعة لكل منهما، ويبيعان في سوق مشترك، والفائز من يملك أكبر رصيد في نهاية الموسم. في كل دورة يعيد الوكيل أمرًا واحدًا لكل وحدة في المزرعة، المزارع أولًا ثم الأيدي المستأجرة بترتيبها، ومعها قائمة أوامر السوق. الموسم 720 دورة: 24 دورة في اليوم، و30 يومًا، والمزرعة 10×10 مربعًا مقسمة إلى أربعة أرباع لا يُفتح منها في البداية إلا ربع واحد.

الكود 20 ملفًا من بايثون، نحو 4650 سطرًا، ولا يستخدم شيئًا خارج المكتبة القياسية. مكتبة `kaggle_environments` لا تظهر إلا في السكربتين اللذين يشغّلان المباريات. لا يوجد نموذج مدرَّب ولا بحث، بل قواعد كتبتُها بنفسي في هذا المستودع وقِستُها على مباريات محلية.

المشاركة المرفوعة كانت ملفًا واحدًا مكتفيًا بذاته، لأن مسابقات المحاكاة في Kaggle تطلب ملفًا واحدًا: `main.py` بحجم 551,125 بايت يحوي الوكيل كله. و`main.py` في هذا المستودع 1,309 بايت ويستورد الوحدات العشرين، فهذا المستودع تنفيذي المستقل، كتبته بنفسي موزعًا على وحدات، وليس الملف المرفوع، ولا يمكن رفع هذا التقسيم إلى وحدات كما هو. أما حزمة V85 المرفوعة فشيء آخر: ملف واحد مدمج مبني على دفاتر Kaggle عامة برخصة Apache-2.0، وأسماء أصحابها مذكورة داخل الملف، وفوقها طبقة من خمس قواعد أضفتها أنا.

### النتيجة في المسابقة

| البند | القيمة |
|---|---|
| المسابقة | Kaggriculture، منافسة محاكاة على Kaggle |
| جوائز المسابقة | 50,000 دولار |
| المشاركون | 21,211 مسجلًا، و11,337 مشاركًا، و10,148 فريقًا، و19,416 مشاركة |
| اسم الفريق | M0h4m3d-Byte |
| الترتيب النهائي | 2115 من 10,148 فريقًا |
| النتيجة النهائية | 4202.9 |
| النسخة المشتركة أخيرًا | V85، والملف المرفوع اسمه `submission_V85_best.tar.gz` |
| الملف المرفوع | `main.py` واحد مكتفٍ بذاته، 551,125 بايت |
| هذا المستودع | تنفيذي المستقل في 20 ملفًا، و`main.py` فيه 1,309 بايت |

### كيف يتخذ الوكيل قراره في الدورة

| المرحلة | الملف | ما تفعله |
|---|---|---|
| قراءة الملاحظة | `gamestate.py` | تحوّل قاموس الملاحظة إلى كائنات مكتوبة: البلاطات، والسوق، والمخزن، والبذور، والمتاجر المفتوحة |
| أوامر السوق | `market.py` | تقرر البيع والشراء والتوظيف وشراء الأرض والبذور، مستقلة عن حركة الوحدات |
| تحليل الحالة | `analysis.py` | عدد الوحدات، وميزانية الحركات، وعدد النباتات والبلاطات الفارغة، والأيام الباقية |
| حصر الفرص | `opportunity.py` | تجمع كل عمل مفيد هذه الدورة في مجموعات مرتبة: سقي، وعلف، وحصاد، وتربية، وتسميد، ونقل |
| توزيع الوحدات | `evaluator.py` | تعطي كل وحدة عملًا واحدًا: عمل في مكانها، أو أقرب هدف غير محجوز بحسب الأولوية |
| الإخراج | `main.py` | تجمع الناتج في القاموس الذي يتوقعه المحيط |

الناتج كل دورة:

```py
{"farmer": ["WATER"], "hands": [["SOUTH"], ["HARVEST"]], "market": [["SELL", "WHEAT", 12], ["HIRE"]]}
```

### الملفات

| الملف | ما يفعله | الحالة |
|---|---|---|
| `main.py` | نقطة الدخول: يبني الحالة، ثم أوامر السوق، ثم خطة الوحدات | مستخدم |
| `gamestate.py` | تحويل الملاحظة إلى كائنات، مع خصائص البلاطة ودوال المرور على المزرعة | مستخدم |
| `constants.py` | أسماء المحاصيل والحيوانات والإجراءات، وتكاليف الشراء، والأسعار الأساسية، وقيم التهيئة الافتراضية | مستخدم |
| `crop_lifecycle.py` | جدول `CROP_CONFIGS`: تكلفة البذرة، والسعر الأساسي، ويوم أول إنتاج، ويوم الذروة، وعدد الحصادات، ونافذة التسميد | مستخدم جزئيًا |
| `demand.py` | جدول ما يطلبه كل متجر، وعدّ المتاجر المفتوحة، والحدود العليا للمحاصيل والحيوانات | مستخدم |
| `economy.py` | جدول الزراعة اليومي، وأهلية التسميد، ومخزون التسميد المحجوز، وقاعدة الحصاد | مستخدم |
| `livestock.py` | حدود الحيوانات، وترتيب الشراء، وحساب ما تملكه من أبقار وأغنام، والهياكل الناقصة، وطلب العلف | مستخدم |
| `analysis.py` | أرقام الحالة المشتقة، وقرار هل ما زال يُزرع | مستخدم |
| `opportunity.py` | بناء قوائم الأعمال المتاحة هذه الدورة | مستخدم |
| `evaluator.py` | توزيع الوحدات على الأعمال بحسب الأولوية والمسافة | مستخدم |
| `task.py` | نوع `Task` ومستويات الأولوية | مستخدم جزئيًا |
| `pathfinding.py` | بحث بالعرض أولًا على كل بلاطات اللوح، وخطوة واحدة نحو الهدف | مستخدم جزئيًا |
| `planner.py` | يربط التحليل بالفرص ثم بالمقيّم في تسلسل واحد | مستخدم |
| `market.py` | أوامر البيع والشراء والتوظيف وشراء الأرض والبذور | مستخدم |
| `telemetry.py` | تسجيل اختياري لكل قرار، متوقف افتراضيًا | مستخدم، متوقف افتراضيًا |
| `test_benchmark.py` | أداة القياس: مباريات متعددة، وتحليل، وفحص عيوب المنطق | مستخدم |
| `head_to_head.py` | مباراة بين الوكيل ومنافس محلي، من المقعدين | مستخدم |
| `rival_agent.py` | منافس مرجعي مكتوب يدويًا يُستخدم أساسًا للمقارنة | مستخدم في القياس |
| `strategy.py` | محرك أطوار قديم، لم يبقَ له أثر في القرار | غير مستخدم |
| `actions.py` | باني أوامر قديم، لم يبقَ له أثر في القرار | غير مستخدم |

`AGENTS.md` ليس وصفًا للوكيل، بل دليل البدء الذي نشرته المسابقة: وصف المحيط، وشكل الملاحظة والإجراء، وأوامر Kaggle CLI.

### أوامر السوق

تصدر الأوامر بهذا الترتيب، والمحيط ينفذ 10 أوامر في الدورة ويُسقط الباقي، لذلك تأتي عمليات البيع أولًا:

1. **البيع** لكل صنف في المخزن. لا تُباع الحيوانات أبدًا لأنها في الطريق إلى هيكل. يُحجز من القمح ما يكفي علف اليوم، ومن التسميد ما تحتاجه الأسرّة. والبيع يحدث إذا بلغ السعر الأساسي أو تجاوزه، أو بلغ المخزن 85 قطعة، أو كان اليوم 15 أو بعده والسعر لا يقل عن 80% من الأساسي، أو بلغ اليوم 28 فيُصفّى كل شيء.
2. **شراء قمح** إذا لم يكفِ المخزن والمحمول لعلف اليوم، بحد 20 وحدة.
3. **شراء حيوان** إذا كان تحت الحد الأعلى، وقبل اليوم 18، وبعد فحص سعر الحليب أو الصوف، ومع وجود هيكل أو بلاطة فارغة.
4. **توظيف** حتى 14 يدًا، بجدول: 4 في اليوم 0، و5 في اليوم 3، و7 في اليوم 7، و10 في اليوم 10، و12 في اليوم 11، و14 في اليوم 12. تكلفة اليد التالية تتبع متتالية فيبوناتشي داخل اليوم نفسه.
5. **شراء أرض** عند فتح ربع جديد، بتكاليف 1000 ثم 2000 ثم 4000، بعد يوم مجدول لكل ربع، وبألا يبقى أكثر من 14 بلاطة فارغة قبل اليوم 12.
6. **شراء بذور** بحسب أهداف ثابتة: 140 قمحًا، و45 فراولة، و12 شمامًا، مع نافذة لكل محصول، وحد 10 بذور في الأمر، وثلاثة محاصيل كحد أقصى في الدورة.

### كيف يحدد الطلب المحفظة

`demand.py` يقرأ المتاجر المفتوحة من الملاحظة، ويحوّلها إلى طلب يومي لكل منتج: كل متجر يستهلك وحدة من كل منتج يطلبه كل 4 دورات، أي 6 وحدات في اليوم، ومضاعفة لذلك في المتاجر التي تطلب منتجًا واحدًا. من هذا الطلب تُشتق الحدود العليا:

| الصنف | الحد الأعلى المتزامن |
|---|---|
| الفراولة | 4 + 12 × عدد المتاجر التي تطلبها، بحد أدنى 16 وأقصى 36 |
| الشمام | 14 دائمًا |
| الجزر | صفر إذا لم يطلبه متجر، وإلا من 6 إلى 20 |
| الطماطم | صفر إذا لم يطلبها متجر، وإلا من 4 إلى 16 |
| البقر | 6 على الأقل، وحتى 10 بحسب طلب الحليب |
| الأغنام | 6 على الأقل، وحتى 12 بحسب طلب الصوف |
| الإوز | صفر، لا يُشترى أبدًا |

### جدول الزراعة

`economy.plant_target` يعطي لكل محصول هدفه في كل يوم، و`plant_queue` يرتب الطلب: فراولة، ثم شمام، ثم جزر، ثم طماطم، ثم قمح.

| المحصول | الأيام | الهدف |
|---|---|---|
| القمح | 0 إلى 11 | 5 |
| القمح | 12 إلى 18 | 13 |
| القمح | 19 إلى 29 | بلا حد |
| الشمام | 0 إلى 9 | 10 |
| الشمام | 10 و11 | 14 |
| الفراولة | 3 إلى 18 | الحد الأعلى من `demand.py` |
| الجزر | 0 إلى 24 | الحد الأعلى من `demand.py` |
| الطماطم | 4 إلى 18 | الحد الأعلى من `demand.py` |

الجدول وحده هو ما يُزرع. في `economy.py` حساب لربحية كل محصول لكل بلاطة في اليوم، مع فحص أن أول إنتاج يقع داخل الموسم، ومعامل ثبات للسعر، وهامش 15% فوق القمح، لكن هذا الحساب لا يُستدعى في هذا الالتزام: `_ranked` معرَّفة ولا يناديها أحد، فالزراعة تتبع جدول الأيام وحدود الطلب وحدهما.

الحصاد أيضًا له قاعدته: المحاصيل ذات الحصاد الواحد تُحصد عند يوم الذروة لا قبل ذلك، إلا الشمام فيُحصد عند أول إنتاج لأن نقد اليوم العاشر هو ما يمول التوسع. والمحاصيل المستمرة تُحصد كلما وجد محصول جاهز.

### الحيوانات

البقر والأغنام يُشترى منها بقدر ما يطلبه السوق، وتُبنى لها الحظائر والمراعي على البلاطات الفارغة. العلف يُشترى من السوق بدل زراعته، لأن تكلفته قريبة من تكلفة زراعته وأسهل في الجدولة، ولأنه ينقص مخزون السوق فيدعم أسعار القمح التي يبيعها الوكيل. الحيوان يُجمع تسميده قبل إطعامه، لأن التسميد له نافذة يوم واحد والعلف له اليوم كله.

### توزيع العمل

الأولوية بين الأعمال في `evaluator.py`:

```
سقي، علف، حصاد نبات، حصاد حيوان، جمع تسميد، تربية، تسميد، نقل من المخزن، وضع حيوان، بناء، اقتلاع، زراعة، إيداع
```

قبل ذلك تحاول كل وحدة عملًا في البلاطة التي تقف عليها: حصاد إن كان النبات جاهزًا، فتسميد إن كان يحمل تسميدًا والنبات مؤهل، فسقي إن لم يُسقَ اليوم. وعلى الهيكل: حصاد، فجمع تسميد، فإطعام إن كان يحمل قمحًا، فتربية. وعلى بلاطة المخزن: إيداع إن تجاوز حمله 25 قطعة، أو جلب حيوان إن وُجد له بيت، أو جلب تسميد، أو جلب قمح.

ثم تُسند بقية الوحدات إلى أقرب هدف غير محجوز، مع حجز الهدف في الدورة نفسها حتى لا تتعارك وحدتان على بلاطة واحدة. وهناك حجزان آخران: وحدة تحمل حيوانًا لا تفعل شيئًا غير وضعه في هيكله، ووحدة تحمل قمحًا أو تسميدًا تبقى لهذا العمل وحده ما دامت هناك حاجة قائمة، حتى لا يسرقها السقي.

### الحركة

`pathfinding.py` يبحث بالعرض أولًا على كل بلاطات اللوح. كل بلاطة قابلة للمرور حتى في الأرباع غير المفتوحة، والقيد الوحيد هو حد اللوح، فالمسار خطوة واحدة في كل دورة نحو الهدف.

### ما لا يستخدمه الوكيل

- `actions.py` كامل: باني أوامر لم يعد يُستورد.
- `strategy.py` كامل: محرك أطوار من نسخة سابقة، حلّ محله جدول الأيام في `economy.py` و`market.py`.
- `TaskBuilder` في `task.py`، وأربع دوال مساعدة في `pathfinding.py`: `nearest_empty`، و`nearest_plant_needing_water`، و`nearest_ready_harvest`، و`nearest_shed_tile`.
- الدوال المساعدة الست في `crop_lifecycle.py`: يُستخدم من الملف جدول `CROP_CONFIGS` فقط.
- `best_crop` و`plantable_crop` و`CAPS` في `economy.py`: `CAPS` ما زال يُستورد في `market.py` ولا يُقرأ.
- `target_counts` و`care_demand` و`harvest_demand` في `livestock.py`.
- `_ranked` في `economy.py` وكل ما لا يُستدعى إلا منها: `_score`، و`profit_per_tile_day`، و`is_viable`، و`tile_days`، و`peak_yield`، و`STABILITY`، و`WHEAT_BEAT_MARGIN`، والدالة `crop_cap`.
- `plant_capacity` في `analysis.py`: يُحسب ويُسجل، ولم يبقَ يدخل في قرار.
- مزرعة الخصم: تُقرأ وتُعرض في `gamestate.py`، ولا يقرأها أي قرار.

### القياس

`test_benchmark.py` هو أداة القياس والاختبار معًا. يشغّل مباريات ويجمع أرقامًا لكل مباراة: نسبة الفوز، والربح، والإيراد لكل صنف، وتوزيع العمل، وخليط المحاصيل، ومنحنى النقد اليومي، وما بقي حيًا في نهاية الموسم، وزمن كل دورة. وله أوضاع:

| الوضع | ما يفعله |
|---|---|
| الافتراضي | عدد من المباريات ضد `starter` أو `random` أو `pass` أو نسخة من الوكيل نفسه، مع تحليل كامل |
| `--ab` | مقارنة النسخة الحالية بنسخة سابقة في سلوك التوظيف، على بذور ثابتة ومن المقعدين |
| `--selfplay` | الوكيل ضد نفسه في السوق المشترك، وهو أقرب قياس إلى سلّم المسابقة |
| `--match` | بوابة معايير: مباريات ضد `starter` و`random` و`pass` و`rival` من المقعدين، ونسبة نقاط لا تقل عن 99% |
| `--days` | قص الموسم عند يوم معين لاختبار طور واحد بسرعة |

وفي نهاية كل تشغيل يطبع قائمة فحص لعيوب المنطق: استثناءات الوكيل، وتجاوز حد أوامر السوق، وضيق النقد، وامتلاء المخزن، وبيع حيوان كان يجب أن يبقى للتربية، والتوظيف المتأخر، وانقطاع السقي أو العلف في آخر الموسم.

`head_to_head.py` يشغّل مباراة مباشرة بين `main.py` ومنافس محلي، من المقعدين، ويطبع الفارق في كل مباراة. و`rival_agent.py` هو المنافس المرجعي المستخدم في هذين السكربتين. و`telemetry.py` يسجل كل قرار في الذاكرة عند تشغيله بمتغير البيئة `KAGG_TELEMETRY=1`، ولا يغير أي قرار.

### طريقة التشغيل

يحتاج الوكيل بايثون 3.10 أو أحدث، لأن `gamestate.py` يستخدم `dataclass(slots=True)`.

فحص أن الملفات تُحمَّل:

```bash
python3 -c "from main import agent_function"
```

تشغيل مباراة محلية:

```py
from kaggle_environments import make

env = make("kaggriculture", configuration={"episodeSteps": 720})
env.run(["main.py", "starter"])
print([(s.status, s.reward) for s in env.steps[-1]])
```

القياس:

```bash
python test_benchmark.py --games 20 --opponent starter
python test_benchmark.py --match --seeds 0 1 2 3
python test_benchmark.py --selfplay
python head_to_head.py --seeds 0 1 2 3
```

محيط `kaggriculture` نفسه يأتي مع المسابقة. النسخ المنشورة من `kaggle-environments` التي فُحصت، حتى 1.25.9، لا تحتويه، فالسكربتان اللذان يشغّلان المباريات يعملان حيث يكون هذا المحيط مثبتًا.

### حالة المستودع

- المستودع تنفيذ مستقل وليس تفكيكًا للنسخة V85: المرفوع ملف واحد مدمج بحجم 551 كيلوبايت، مبني على دفاتر عامة برخصة Apache-2.0 وفوقها طبقة قواعد أضفتها أنا، وهذا المستودع كتبته بنفسي كوحدات. والملف المرفوع محفوظ كما هو في `submission/submission_V85_best.tar.gz`، فأسماء أصحاب الدفاتر تبقى ظاهرة فيه.
- المستودع يُستورد ويبني الوكيل: `python -c "import main"` ينجح. كان الالتزام الأخير لا يعمل كما هو، فسُدَّت الأسماء الناقصة (`MILK_PRICE_THRESHOLD` و`WOOL_PRICE_THRESHOLD` و`ANIMAL_CASH_BUFFER` في `constants.py`، و`LAND_SCHEDULE` في `market.py`)، ونُقلت `_seed_orders` إلى داخل `MarketManager`.
- `head_to_head.py` يأخذ مجلد المنافس من `--rival-dir` أو من متغير البيئة `KAG_RIVAL_DIR`، بعد أن كان مسار ويندوز ثابتًا على جهاز صاحب المستودع.
- حجم اللوح، وعدد الدورات في اليوم، وطول الموسم تُقرأ من `constants.py` لا من الملاحظة، فلو تغيّرت التهيئة في المباراة لقُرئت شبكة بالحجم الخطأ.
- شراء البذور يتبع أهدافًا ثابتة في `market.py` داخل `PLANT_TARGETS`، والزراعة تتبع `economy.plant_target`، فالسياسيتان غير متوافقتين: يُشترى القمح حتى 140 نبتة، ويُزرع بخمس نبتات في الأيام الأولى.
- وضع `--ab` في `test_benchmark.py` لم يبقَ يغيّر شيئًا: يبدّل `HIRE_CUTOFF_DAY`، وهو معرَّف في `market.py` ولم يبقَ يُقرأ.
- لا يوجد `requirements.txt` ولا رخصة ولا اختبارات وحدة. `test_benchmark.py` هو الاختبار.

### قواعد اللعبة

قواعد المسابقة نفسها، كما نشرتها، في [docs/game-rules.md](docs/game-rules.md). ومحيط اللعبة وشكل الملاحظة وأوامر Kaggle CLI في [AGENTS.md](AGENTS.md).

---

<a id="english" name="english"></a>
## English

An agent that plays Kaggriculture, a Kaggle simulation competition in which two players each run a farm, sell into one shared market, and the larger bank at the end of the season wins. Every turn the agent returns one action for each unit on the farm, the farmer first and then the hired hands in order, plus a list of market orders. A season is 720 turns: 24 turns a day for 30 days, on a 10 by 10 farm of four quadrants, only one of which is unlocked at the start.

The code is 20 Python files, about 4,650 lines, and it uses nothing outside the standard library. `kaggle_environments` appears only in the two scripts that run games. There is no trained model and no search: the code in this repository is my own rule-based implementation, which I wrote and measured against local games.

The uploaded submission was one self-contained file, because Kaggle simulation competitions take a single file: a `main.py` of 551,125 bytes with the whole agent inside it. The `main.py` in this repository is 1,309 bytes and imports the 20 modules, so this repository is my own implementation written as modules, not the uploaded file, and the module layout here could not be submitted as it stands. The uploaded V85 bundle is a different thing: one merged file built on public Apache-2.0 Kaggle notebooks, with those notebooks' authors credited inside that file, and my own layer pack of five rules on top.

### Competition result

| Item | Value |
|---|---|
| Competition | Kaggriculture, a Kaggle simulation competition |
| Prize pool | $50,000 |
| Field | 21,211 entrants, 11,337 participants, 10,148 teams, 19,416 submissions |
| Team name | M0h4m3d-Byte |
| Final rank | 2115 of 10,148 teams |
| Final score | 4202.9 |
| Version submitted last | V85, uploaded as `submission_V85_best.tar.gz` |
| Uploaded file | one self-contained `main.py`, 551,125 bytes |
| This repository | my own modular implementation: 20 files, with a 1,309 byte `main.py` |

### How a turn is decided

| Stage | File | What it does |
|---|---|---|
| Read the observation | `gamestate.py` | Turns the observation dict into typed objects: tiles, market, shed, seeds, unlocked shops |
| Market orders | `market.py` | Decides selling, buying, hiring, land and seeds, independently of unit movement |
| State analysis | `analysis.py` | Unit count, action budget, plant and empty-tile counts, days left |
| Opportunity list | `opportunity.py` | Collects every useful job this turn into groups: water, feed, harvest, animal work, fertilize, hauling |
| Unit assignment | `evaluator.py` | Gives every unit one action: a job under its feet, or the nearest unclaimed target by priority |
| Output | `main.py` | Assembles the dict the environment expects |

The return value each turn:

```py
{"farmer": ["WATER"], "hands": [["SOUTH"], ["HARVEST"]], "market": [["SELL", "WHEAT", 12], ["HIRE"]]}
```

### Files

| File | What it does | Status |
|---|---|---|
| `main.py` | Entry point: builds the state, then market orders, then the unit plan | used |
| `gamestate.py` | Parses the observation into objects, with tile properties and farm iterators | used |
| `constants.py` | Names for crops, animals and actions, purchase costs, base prices, config defaults | used |
| `crop_lifecycle.py` | The `CROP_CONFIGS` table: seed cost, base price, first yield day, peak day, yield count, fertilize window | partly used |
| `demand.py` | What each shop consumes, shop instance counting, crop and animal caps | used |
| `economy.py` | The daily planting schedule, fertilize eligibility, the fertilizer reserve, the harvest rule | used |
| `livestock.py` | Animal caps, buy order, what you own, missing structures, feed demand | used |
| `analysis.py` | Derived state numbers, and whether the farm still plants | used |
| `opportunity.py` | Builds the job lists available this turn | used |
| `evaluator.py` | Assigns units to jobs by priority and distance | used |
| `task.py` | The `Task` type and its priority levels | partly used |
| `pathfinding.py` | Breadth-first search over every tile, one step toward the target | partly used |
| `planner.py` | Chains analysis, opportunities and assignment into one call | used |
| `market.py` | Sell, buy, hire, land and seed orders | used |
| `telemetry.py` | Optional per-decision logging, off by default | used, off by default |
| `test_benchmark.py` | The measurement tool: many games, analytics, logic-flaw checks | used |
| `head_to_head.py` | One agent against a local rival, both seatings | used |
| `rival_agent.py` | A hand-written reference opponent used as a baseline | used by the benchmark |
| `strategy.py` | An older phase engine, no longer reached by any decision | unused |
| `actions.py` | An older action builder, no longer reached by any decision | unused |

`AGENTS.md` is not a description of the agent. It is the getting-started guide the competition published: the environment, the observation and action formats, and the Kaggle CLI commands.

### Market orders

Orders go out in this order, and the environment processes 10 per turn and drops the rest, so sells come first:

1. **Sell** every item in the shed. Animals are never sold, because they are on their way to a structure. Wheat is held back to cover today's feeding, and fertilizer is held back for the beds that need it. A sale happens when the price reaches or passes the base price, or the shed holds 85 items, or it is day 15 or later and the price is at least 80% of base, or it is day 28 and everything is liquidated.
2. **Buy wheat** when the shed and the carried load cannot cover today's feeding, up to 20 units.
3. **Buy an animal** while under the cap and before day 18, after a price check on milk or wool, and only when a structure or an empty tile can take it.
4. **Hire** up to 14 hands on a schedule: 4 on day 0, 5 on day 3, 7 on day 7, 10 on day 10, 12 on day 11, 14 on day 12. Each further hire that day costs the next Fibonacci number.
5. **Buy land** to open the next quadrant, at 1000, then 2000, then 4000, after that quadrant's scheduled day, and only when 14 or fewer empty tiles are waiting before day 12.
6. **Buy seeds** against fixed targets: 140 wheat, 45 strawberry, 12 melon, each inside its own day window, at most 10 seeds per order and 3 crops per turn.

### How demand sets the portfolio

`demand.py` reads the unlocked shops from the observation and turns them into daily demand per product: every shop consumes one unit of each product it wants every 4 turns, which is 6 units a day, doubled for shops that want a single product. The caps come from that demand:

| Item | Concurrent cap |
|---|---|
| Strawberry | 4 + 12 × the shops that want it, at least 16 and at most 36 |
| Melon | 14 always |
| Carrot | zero with no shop demand, otherwise 6 to 20 |
| Tomato | zero with no shop demand, otherwise 4 to 16 |
| Cow | at least 6, up to 10 with milk demand |
| Sheep | at least 6, up to 12 with wool demand |
| Goose | zero, never bought |

### The planting schedule

`economy.plant_target` gives each crop its target for the day, and `plant_queue` orders the work: strawberry, then melon, then carrot, then tomato, then wheat.

| Crop | Days | Target |
|---|---|---|
| Wheat | 0 to 11 | 5 |
| Wheat | 12 to 18 | 13 |
| Wheat | 19 to 29 | unbounded |
| Melon | 0 to 9 | 10 |
| Melon | 10 and 11 | 14 |
| Strawberry | 3 to 18 | the cap from `demand.py` |
| Carrot | 0 to 24 | the cap from `demand.py` |
| Tomato | 4 to 18 | the cap from `demand.py` |

The table alone decides what gets planted. `economy.py` also carries a profit-per-tile-day ranking for every crop, with a check that the first yield falls inside the season, a price-stability factor, and a 15% margin over wheat, but nothing reaches it at this commit: `_ranked` is defined and never called, so planting follows the day table and the demand caps only.

Harvesting has its own rule: one-time crops are harvested at their peak day and not before, except melon, which is harvested at its first yield because the day-10 cash is what funds the expansion. Ongoing crops are harvested whenever a scheduled yield is waiting.

### Animals

Cows and sheep are bought up to what demand supports, and coops and pastures are built on empty tiles. Feed is bought rather than grown, because its cost is close to growing it, it is easier to schedule, and buying it drains market inventory, which supports the agent's own wheat sales. An animal's fertilizer is collected before it is fed, because fertilizer has a one-day window and feeding has the whole day.

### Work assignment

The priority order in `evaluator.py`:

```
water, feed, harvest plant, harvest animal, collect fertilizer, care, fertilize, pickup, place animal, build, dig, plant, drop
```

Before that, every unit tries a job on the tile it stands on: harvest if the plant is ready, then fertilize if it carries fertilizer and the plant is eligible, then water if the plant is dry today. On a structure: harvest, then collect fertilizer, then feed if it carries wheat, then care. On a shed tile: drop if it carries more than 25 items, or fetch an animal that already has a home, or fetch fertilizer, or fetch wheat.

The remaining units go to the nearest unclaimed target, and the target is claimed for the turn so two units never chase the same tile. Two more holds apply: a unit carrying an animal does nothing but place it in its structure, and a unit carrying wheat or fertilizer stays on that job while the need lasts, so watering does not steal it.

### Movement

`pathfinding.py` runs a breadth-first search over every tile. Every tile is passable, including the quadrants that are not unlocked yet, and the only constraint is the board edge, so a unit steps once per turn toward its target.

### What is not used

- `actions.py` in full: an action builder that is no longer imported.
- `strategy.py` in full: a phase engine from an earlier version, replaced by the day schedules in `economy.py` and `market.py`.
- `TaskBuilder` in `task.py`, and four helpers in `pathfinding.py`: `nearest_empty`, `nearest_plant_needing_water`, `nearest_ready_harvest`, `nearest_shed_tile`.
- The six helper functions in `crop_lifecycle.py`: only the `CROP_CONFIGS` table is used from that file.
- `best_crop`, `plantable_crop` and `CAPS` in `economy.py`: `CAPS` is still imported by `market.py` and never read.
- `target_counts`, `care_demand` and `harvest_demand` in `livestock.py`.
- `_ranked` in `economy.py`, and everything only it reaches: `_score`, `profit_per_tile_day`, `is_viable`, `tile_days`, `peak_yield`, `STABILITY`, `WHEAT_BEAT_MARGIN`, and the `crop_cap` function.
- `plant_capacity` in `analysis.py`: computed and logged, no longer part of a decision.
- The opponent's farm: parsed and exposed by `gamestate.py`, and read by no decision.

### Measuring it

`test_benchmark.py` is both the benchmark and the test suite. It runs games and collects numbers per game: win rate, profit, revenue by item, how labor was spent, the crop mix, the daily cash curve, what was still alive at the end of the season, and the time each turn took. Its modes:

| Mode | What it does |
|---|---|
| default | N games against `starter`, `random`, `pass` or the agent itself, with the full analytics |
| `--ab` | the current version against an earlier hiring behavior, on fixed seeds, both seatings |
| `--selfplay` | the agent against itself in the shared market, the closest local stand-in for the ladder |
| `--match` | a criterion gate: games against `starter`, `random`, `pass` and `rival` from both seatings, at 99% points or better |
| `--days` | cuts the season at a given day to stress one phase quickly |

Every run ends with a logic-flaw checklist: agent exceptions, market-order cap overflow, a bankroll squeeze, shed overflow, selling a live animal, late hiring, and watering or feeding gaps at the end of the season.

`head_to_head.py` plays `main.py` against a local rival from both seatings and prints the margin per game. `rival_agent.py` is the reference opponent those two scripts use. `telemetry.py` records every decision in memory when started with `KAGG_TELEMETRY=1`, and cannot change a decision.

### How to run

The agent needs Python 3.10 or newer, because `gamestate.py` uses `dataclass(slots=True)`.

Check that the files load:

```bash
python3 -c "from main import agent_function"
```

Run one local game:

```py
from kaggle_environments import make

env = make("kaggriculture", configuration={"episodeSteps": 720})
env.run(["main.py", "starter"])
print([(s.status, s.reward) for s in env.steps[-1]])
```

Measure it:

```bash
python test_benchmark.py --games 20 --opponent starter
python test_benchmark.py --match --seeds 0 1 2 3
python test_benchmark.py --selfplay
python head_to_head.py --seeds 0 1 2 3
```

The `kaggriculture` environment itself ships with the competition. The published `kaggle-environments` releases checked, up to 1.25.9, do not include it, so the two scripts that run games work where that environment is installed.

### State of the repository

- The repository is my own implementation, not a split of V85: the upload was one inlined file of 551 KB, built on public Apache-2.0 Kaggle notebooks with my own layer pack on top. The uploaded file itself is kept unchanged at `submission/submission_V85_best.tar.gz`, so the credits inside it stay verifiable.
- The repository imports and builds the agent: `python -c "import main"` succeeds. The last commit did not run as committed, so the missing names were defined (`MILK_PRICE_THRESHOLD`, `WOOL_PRICE_THRESHOLD` and `ANIMAL_CASH_BUFFER` in `constants.py`, `LAND_SCHEDULE` in `market.py`) and `_seed_orders` was moved inside `MarketManager`.
- `head_to_head.py` takes the opponent folder from `--rival-dir` or the `KAG_RIVAL_DIR` environment variable, where it used to hold a fixed Windows path from the author's machine.
- Board size, turns per day and season length are read from `constants.py` rather than from the observation, so a different match configuration would be read against the wrong grid.
- Seed buying follows the fixed targets in `market.py` (`PLANT_TARGETS`), while planting follows `economy.plant_target`, so the two policies are not reconciled: wheat is bought up to 140 plants and planted at five in the early days.
- The `--ab` mode in `test_benchmark.py` no longer changes anything: it switches `HIRE_CUTOFF_DAY`, which is defined in `market.py` and no longer read.
- There is no `requirements.txt`, no license, and no unit tests. `test_benchmark.py` is the test suite.

### Game rules

The competition's own rules are in [docs/game-rules.md](docs/game-rules.md). The environment, the observation format and the Kaggle CLI are in [AGENTS.md](AGENTS.md).

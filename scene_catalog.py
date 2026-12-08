"""Original camera, scene and art-direction vocabulary for Scenario Studio."""

# Each option carries a UI label, an English instruction, its Chinese use, and a Chinese usage hint.
# Groups marked camera or style contribute fixed text. Guide groups inform Qwen's visible scene details.
TAG_GROUPS = [
    ("framing", "景别", "camera", True, {
        "macro": ("极近特写", "Make one small surface detail fill the shot.", "只呈现一个微小细节及紧邻材质。"),
        "close": ("近身特写", "Frame the face, hands or the requested object tightly.", "让脸、手或杯缘占主要画面，远处布景退后。"),
        "bust": ("胸像", "Frame the head and shoulders, ending at the upper chest.", "保留头、肩和胸口上缘，手只有举到镜头内才可见。"),
        "half": ("半身", "Frame from the waist upward.", "腰上取景，适合同时交代表情和手里的物件。"),
        "three_quarter_body": ("膝上取景", "Frame from just above the knees to above the head.", "能同时看见上身姿态和大腿上部，鞋不入画。"),
        "full": ("人物全身", "Show the full human figure and visible physical support.", "留出头顶、脚底及接触面，适合走动、站稳或完整坐姿。"),
        "wide": ("自然远景", "Give the environment most of the image; let the whole subject read at a smaller scale.", "环境占主画幅，人物全身仍可辨认。"),
        "extreme_wide": ("极远景", "Use the subject as a small scale marker within the wider setting.", "让地形、城市或大型结构统领画面，人物只作尺度参照。"),
    }),
    ("height", "机位高度", "camera", True, {
        "eye": ("平视", "Place the lens at the subject's eye height with a level viewing axis.", "以眼睛为水平基准。"),
        "chest_level": ("胸口高度", "Place the lens near the subject's chest height and keep the viewing axis level.", "位置比眼睛低，仍平着拍；可用柜台或窗边作参照。"),
        "waist_level": ("腰位平拍", "Place the lens at waist height and keep the viewing axis level.", "降低相机高度但保持水平，适合看路面和站姿。"),
        "seated_eye": ("坐姿视线", "Use the eye height of a seated observer and a level viewing axis.", "相机和坐着的人视线接近，适合长凳、窗边和餐桌。"),
        "high": ("斜俯视", "Place the lens above the action and look diagonally downward.", "从上方斜着看，仍能看见对象的部分侧面。"),
        "overhead": ("正上方", "Position the lens directly overhead and look straight down.", "主要看朝上的表面，借遮挡关系决定侧面是否可见。"),
        "low": ("斜仰视", "Place the lens below eye height and look diagonally upward.", "看见主体或结构的下表面，机位无需贴地。"),
        "floor_level": ("贴地平拍", "Keep the lens above the floor with a level viewing axis.", "相机接近地面但不仰拍，地缝和家具脚提供直观参照。"),
        "floor": ("贴地仰视", "Position the lens above the floor and angle it upward.", "必须留有相机与地面之间的空间；低于桌面的镜头不能看透桌板。"),
        "under": ("正下方", "Look vertically upward through an actual open space below the subject.", "延伸用法。只在存在真实开口时使用，构图卡需要确认相机能放进去。"),
    }),
    ("orientation", "取景方向", "camera", True, {
        "front": ("正面", "Face the protagonist directly.", "从人物正前方拍，适合对称动作和读表情。"),
        "side": ("侧面", "Look perpendicular to the protagonist's facing direction.", "让鼻尖、肩线和身体沿侧面轮廓读出来。"),
        "three_quarter": ("斜侧面", "Use a front three-quarter orientation with distinct near and far sides.", "留出人物近侧和远侧，减少手和脸的重叠。"),
        "back": ("背面", "View the protagonist from behind.", "从背后拍，动作和轮廓可成为主要信息。"),
        "rear_three_quarter": ("斜后方", "View from a rear three-quarter position, showing the back and the nearer side.", "适合回眸、尾随；露脸程度取决于头部有没有回转。"),
        "over_shoulder": ("过肩", "Use one cropped shoulder to frame the visible action on a farther plane.", "借一个近处肩部框住远处动作，避免交叉出第二套镜头。"),
        "first_person": ("第一人称", "Maintain the observer's viewpoint and show only what that observer would see.", "像本人坐在桌边或走在别人后面，可见的手从真实位置入画。"),
    }),
    ("lens", "镜头特性", "camera", True, {
        "normal_lens": ("标准镜头", "Use a normal lens with restrained perspective distortion.", "减少广角夸张，适合饮料店、厨房和动作中景。"),
        "wide_lens": ("广角", "Use a wide lens with restrained distortion, retaining the chosen camera position and crop.", "强化近大远小，仍遵守构图卡选定的裁切和机位。"),
        "long_lens": ("长焦压缩", "Use a longer lens and gentle depth compression within the chosen framing.", "让近远层更贴近，适合管口、长廊纵深和远处角色。"),
    }),
    ("perspective", "透视组织", "camera", True, {
        "one_point": ("单点透视", "Lead dominant receding edges toward one principal vanishing point.", "用地砖、站棚或廊环指向同一个主消失点。"),
        "corner_perspective": ("转角纵深", "Give the visible planes of the architectural corner distinct, consistent receding directions.", "把墙、橱窗或地面的两个面分开，适合街角与室内角落。"),
        "flattened_perspective": ("正对平面", "Keep the principal wall, shelf or window square to the chosen view, with shallow perspective.", "让玻璃格、货架或布帘像清楚的平面，不夸大远近。"),
    }),
    ("focus", "景深和清晰范围", "camera", True, {
        "deep_focus": ("前后层清晰", "Keep the important foreground and background layers readable at their own scale.", "突出空间结构，前中后景仍可辨认。"),
        "subject_focus": ("主体清晰 · 背景柔化", "Give the named focal subject the sharpest edges and soften distant shapes.", "细节集中到人物和接触点，远处只留大形。"),
        "contact_focus": ("焦点在手或接触点", "Concentrate the sharpest local detail on the explicitly approved contact or held object.", "如手指和杯壁、手掌和玻璃。接触点以构图卡为准。"),
    }),
    ("roll", "镜头滚转", "camera", False, {
        "dutch": ("倾斜镜头", "Rotate the photographed frame consistently without changing subject posture or camera height.", "让整幅画同方向倾斜，能与特写、全身等景别组合。"),
    }),
    ("place", "环境与布景", "guide", False, {
        "interior": ("室内", "Use interior boundaries, room edges and fixtures for actual spatial cues.", "使用房间边界和灯具定空间。"),
        "exterior": ("室外", "Establish open air, a ground plane and the distant setting.", "用地面、空气和远处环境说明人在户外。"),
        "nature": ("自然风光", "Build the setting around landform, vegetation or water with readable layers.", "地形、植被或水体负责建立空间。"),
        "park": ("公园", "Use the park's walkways, grouped plants and open spaces to separate the action.", "用连续步道、植被组团和留白突出散步。"),
        "street": ("街道", "Make paving lines and the building fronts agree on the same street geometry.", "道路、门窗和店面共同确认街道方向。"),
        "store": ("商店", "Keep shelves, counter and customer aisle spatially distinct.", "让柜台、货架和顾客通道各守一层。"),
        "card_shop": ("卡牌店", "Use the approved shop layout; the card visibility on the scene card governs what can be depicted.", "可见牌面由构图卡决定。"),
        "office": ("办公室", "Organize the office around a defined work or circulation zone.", "办公区和通行区分开，门框、墙和地面走线有几何关系。"),
        "supermarket": ("超市", "Organize the scene around one aisle, leaving shelves and products subordinate to the action.", "货架和通道写法。"),
        "cafe": ("咖啡馆", "Use a fixed viewpoint relative to the counter or window and readable cafe furnishings.", "先定相机与柜台或窗的关系，再写杯具和反光。"),
        "bakery": ("面包房", "Separate the working counter, bread trays and racks into readable planes.", "把木柜台、面包托盘与后方层架分清。"),
        "kitchen": ("厨房", "Anchor the activity to one counter and keep spare utensils out of the main action.", "动作集中在台面，空区域帮手和杯子立起来。"),
        "classroom": ("教室", "Use a few repeated desks and a readable wall or window line.", "用课桌重复和窗线排出室内深度。"),
        "library": ("图书馆", "Separate the reading surface from the rows of shelves.", "桌面负责动作，书架负责空间，不必逐个强调书脊。"),
        "corridor": ("长廊", "Use repeating bays or frames with consistent receding spacing.", "让门、梁或环结构按远近缩小。"),
        "stairwell": ("楼梯间", "Give each flight, landing and vertical wall a distinct position.", "先画清落脚平台，再交代各层楼梯与竖井的关系。"),
        "station": ("站台 · 公交站", "Use the shelter edge, bench or platform line to organize depth.", "棚梁、站台边、长凳按同一个空间排列。"),
        "alley": ("巷弄", "Build depth from two facing walls and the narrow ground plane between them.", "两墙夹住地面，近处遮挡和远端开口区别处理。"),
        "rooftop": ("天台 · 阳台", "Use the parapet, building edge and distant horizon as distinct boundaries.", "女儿墙或栏杆与楼层边缘分开，远处天际线保留。"),
        "forest": ("森林小径", "Keep a continuous footpath and group the trunks by depth.", "脚下步道连续，树干按距离成组。"),
        "coast": ("海岸 · 堤坝", "Define the shoreline, the safe standing plane and the sea beyond it.", "明确岸线、脚下平台、远处水面处于不同距离。"),
        "snowfield": ("雪原", "Use the pale ground as a continuous plane; keep only the relevant tracks and distant landmarks.", "用地平线与少量脚印避免一片雪把人埋掉。"),
        "greenhouse": ("玻璃温室", "Separate the glazed frame, grouped plants and the visible walking surface.", "金属框架、植物和步道分层，玻璃的透明区域限定在具体窗格。"),
        "industrial": ("工坊 · 工业空间", "Establish one dominant working structure and its physical supports.", "先写最主要的设备及吊挂或基座，再安排人和细部。"),
    }),
    ("props", "动物和道具", "guide", False, {
        "dog": ("狗", "Keep the dog a separate secondary animal with a clear outline and approved point of contact.", "狗和主角分开安排，接触点以构图卡为准。"),
        "cat": ("猫", "Keep the cat's position and supporting surface legible.", "清楚交代猫的位置以及它是站、坐还是被抱着。"),
        "leash": ("牵引绳", "Show one continuous leash between the grip and visible attachment point.", "在手与可见扣点之间画一条连续的线。"),
        "cards": ("可见卡牌", "Describe only the card surfaces permitted by the confirmed viewpoint.", "桌底不能看透桌板，牌面与牌背以构图卡为准。"),
        "umbrella": ("雨伞", "Give the umbrella one grip, a readable rim and a specific overlap with rain and the subject.", "伞柄、握点、伞缘和雨线的遮挡关系明确。"),
        "drink_cup": ("饮料杯 · 马克杯", "Anchor the cup to the hand or surface; show its rim and material only where visible.", "先定是手持还是放置，再写杯缘、手指和杯身材质。"),
        "drink_can": ("易拉罐", "Give the can a clear grip or base, a stable cylindrical shape and a small material highlight.", "圆柱形、罐底和握点为主，的接触写法。"),
        "book": ("书或纸页", "Give the readable pages an actual supporting hand or surface.", "让纸页确实由桌面或手承托。"),
        "lantern": ("纸灯笼", "Locate the lantern's handle or suspension and its local light." , "注意吊点或提手，暖光从纸面发出并落到附近实体。"),
        "stool": ("矮凳或长凳", "Use the seat plane, legs and supporting floor only where the confirmed crop shows them.", "坐面承托身体、凳脚落地，半身外的部分无需写。"),
        "plants": ("盆栽或绿植", "Group plants by size and leave clear gaps around the action.", "大小植株组团，别在头脸或手边堆成一团。"),
    }),
    ("composition", "构图与遮挡", "style", False, {
        "depth_layers": ("前中后景分层", "Build distinct foreground, subject and background layers; specify visible overlaps on their own planes.", "近处立边、中景动作、远处大形各有位置。"),
        "frame_opening": ("门窗框景", "Use an existing doorway, window or opening to bracket the visible action; keep its edges off important features.", "利用已有开口框住主体，把脸、手和动作留在空处。"),
        "foreground_occlusion": ("局部前景遮挡", "Keep foreground occlusion limited to the edges or areas confirmed in the scene card.", "让遮挡是有限的层次，重要接触点别被挡住。"),
        "negative_space": ("干净留白", "Reserve an uncluttered area around the primary silhouette and motion direction.", "留空的墙面、地面或空气用来突出主体和动作。"),
        "diagonal_flow": ("斜线引导", "Use a structural edge or repeated sequence already present to guide attention diagonally.", "用道路线、吊轨、楼梯或构件把视线带到主体。"),
        "center_axis": ("建筑中轴", "Use the main structure's axis to organize the background while respecting the subject's confirmed position.", "把建筑或步道定在轴线上，人物仍按构图卡摆放。"),
        "repeating_forms": ("远近重复构件", "Repeat one relevant form at progressively smaller scale and contrast as it recedes.", "栏柱、树干或灯沿远处变小变淡，给出可读的连续深度。"),
    }),
    ("time", "时间和环境光", "style", True, {
        "day": ("日间", "Keep the environmental light consistent with visible daylight.", "日间光方向和影子必须对得上。"),
        "morning": ("清晨", "Keep daylight low and cool overall, with localized warm light where the sun reaches.", "清晨可以用低角度光和局部暖色，暗处保留清冷。"),
        "golden_hour": ("傍晚金光", "Keep warm low sunlight localized to exposed planes and edges, with cooler open shadows.", "傍晚暖光只落在有照射的面和边缘。"),
        "blue_hour": ("蓝调暮色", "Use a cool dusk field and a few warmer practical sources on nearby surfaces.", "天色偏蓝，暖色来自有位置的灯或橱窗。"),
        "night": ("夜间", "Use a restrained dark environment with visible light from the scene's actual sources.", "暗环境保留结构，亮处由具体光源照出来。"),
        "overcast": ("阴天散射光", "Use broad diffuse sky illumination and soft contact shadows on exposed surfaces.", "亮度分布比较均匀，接触阴影短而柔。"),
    }),
    ("light", "光线与对比", "style", False, {
        "window_key": ("窗光", "Let light from the confirmed window shape the nearby planes; keep its falloff related to distance from the opening.", "用窗的位置、距离和遮挡说明光怎么进来。"),
        "side_light": ("侧光", "Use a lateral key to separate the lit and shaded faces of the visible forms.", "侧照显示体积和纹理，投影方向与光源相反。"),
        "rim_light": ("逆光描边", "Place the strongest rim only on edges facing the backlight source.", "轮廓的亮边有朝向，避免全身一圈发光。"),
        "practical_light": ("场景内灯具", "Attach each practical glow and cast shadow to an existing bulb, sign, lamp or lantern.", "让光来自画面里的灯具或可推断的灯位。"),
        "lamplight_pool": ("单灯光圈", "Keep one local pool of light on a defined surface and the rest of the setting quieter.", "如台灯照亮桌面的一块，其他地方保留暗部。"),
        "hard_shadow": ("清晰投影", "Use defined cast edges where a small unobstructed light source reaches a surface.", "清晰投影来自面积小、方向确定的光源。"),
        "soft_shadow": ("柔影", "Use gradual shadow transitions from a large source while keeping actual contacts legible.", "让大片阴影柔和，真正贴合的位置仍清楚。"),
        "warm_cool": ("冷暖分区", "Keep warm and cool light attached to different plausible sources or surfaces.", "冷暖分给不同光源，避免一层颜色盖到全图。"),
    }),
    ("material", "表面材质", "style", False, {
        "stone": ("石材 · 地砖", "Describe a few stone joints, exposed edges and contact marks where visible.", "石板接缝和接触位置对齐，皮肤与硬表面不互相穿入。"),
        "concrete": ("粗砺混凝土", "Keep concrete matte, with pores and chipped edges concentrated near the viewer.", "只在近处强调孔隙、掉角和浇筑接缝。"),
        "wood_grain": ("木纹", "Expose restrained wood grain on selected edges and let gloss follow the real finish.", "木纹沿板面，不让整张画都变成纹理。"),
        "clear_glass": ("通透玻璃", "Place small edge highlights and transmission only on actual glass surfaces.", "边缘亮或弯曲，透视和折射限定在真实玻璃。"),
        "frosted_glass": ("磨砂玻璃", "Diffuse transmitted shapes through frosted material, keeping frames and direct edges clear.", "磨砂只模糊玻璃后面，窗框仍清楚。"),
        "brushed_metal": ("拉丝金属", "Use restrained directional sheen along the grain of visible metal.", "高光顺加工纹变化，集中在实际构件和扣件。"),
        "glazed_ceramic": ("釉面陶瓷", "Use broad glazed highlights on curved ceramic and a distinct matte edge if present.", "高光沿杯或陶瓷壳曲率，掉釉和厚边放在近处。"),
        "paper_fiber": ("纸纤维 · 纸面", "Use paper fibre, folds or translucent edges only on the visible paper objects.", "纸页、折角或灯笼才有纸纤维，其他表面独立描述。"),
        "fabric_weave": ("织物纹理", "Concentrate visible weave and folds on existing fabric surfaces within the crop.", "写近处布料的褶皱和走向，角色服装款式仍由使用者在工作流填入。"),
        "mirror_water": ("静水镜面", "Keep the reflection on the actual water plane, with only local breaks at disturbances.", "倒影留在水面，遇边界或轻微波动才断开。"),
    }),
    ("effects", "天气与视觉效果", "style", False, {
        "light_rain": ("细雨", "Restrict rain lines and droplets to exposed air and surfaces that catch them.", "雨落在露天和玻璃，屋里不凭空下雨。"),
        "wet_reflection": ("湿面局部反光", "Break reflections at paving seams or edges and keep them attached to the visible wet surface.", "反光只在湿处，砖缝和干区会切断反射。"),
        "morning_mist": ("层雾 · 远景褪色", "Reduce contrast with distance and leave the important nearby silhouettes clear.", "雾用来区分距离，主体的轮廓和接触位置留清楚。"),
        "snowflakes": ("细雪", "Confine small flakes to plausible layers of open air, keeping the focal silhouette readable.", "小雪花按空间分层，重点位置留干净。"),
        "refraction": ("玻璃折射", "Limit displacement, doubled edges or magnification to rays crossing the visible glass or water boundary.", "折射只出现在穿过玻璃或水的部分。"),
        "caustics": ("焦散光斑", "Project light patterns only from a plausible transparent or reflective source onto visible receiver surfaces.", "先有玻璃或水，再把光斑投到具体接收面。"),
        "suspended_drops": ("近处水珠", "Place a few sharp droplets on a believable edge or in the approved action and soften the rest.", "水滴要有来源，近远清晰度有区别。"),
        "heat_haze": ("热浪扰动", "Keep subtle wavering air over the warmed distant plane, away from the main silhouette.", "热浪贴着远处受热平面，脸和前景动作保持清楚。"),
        "graphic_slices": ("局部扫描切片", "Keep any graphic slices on a few environmental edges, away from the main face and contact.", "局部编辑效果放在结构边缘，核心角色和动作留清晰。"),
    }),
    ("palette", "色盘倾向", "style", True, {
        "chalk_pale": ("白垩冷白", "Let chalk white and pale neutral minerals dominate the visible environment.", "环境以冷白、浅灰为大面积，角色外观由使用者在工作流填入。"),
        "cobalt_accents": ("冷白 · 钴蓝少量强调", "Keep cobalt accents localized on a few environmental seams or edges within a pale field.", "把钴蓝限制在背景接缝或边缘，保留大面积浅色。"),
        "amber_accents": ("深色底 · 琥珀亮部", "Build a restrained dark field with small amber accents near existing light sources.", "深色铺底，暖光只占靠近真实灯源的小面积。"),
        "fog_neutral": ("浅雾灰 · 低饱和", "Use pale low-saturation values in the distance and preserve the nearer material contrast.", "远处浅灰低饱和，近处材质仍分得开。"),
        "ink_and_white": ("墨色与留白", "Use restrained ink-dark shapes separated by broad open light areas.", "用大面积浅色和少量清楚的深色块组织画面。"),
    }),
]

TAG_TERMS = {key: info[1] for _, _, _, _, options in TAG_GROUPS for key, info in options.items()}
PUBLIC_GROUPS = [
    (label, single, {key: (info[0], info[2]) for key, info in options.items()},
     "camera" if group in ("framing", "height", "orientation") else "basic" if group == "roll" else "advanced")
    for group, label, _, single, options in TAG_GROUPS
]
TAG_CATALOG = {label: {key: info[0] for key, info in options.items()}
               for _, label, _, _, options in TAG_GROUPS}


def instructions(tags, groups=None, stage=None):
    selected = set(tags)
    return [option[1] for group, _, mode, _, options in TAG_GROUPS
            if (groups is None or group in groups) and (stage is None or mode == stage)
            for key, option in options.items() if key in selected]

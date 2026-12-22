# 车身概念图来源

三幅透明 PNG 由内置图像生成工具 `image_gen` 产生，用于十套交互提案。造型参考项目原创 Fastback 的本地展示视图。未使用厂家 CAD、商标或第三方车型素材。相机、漆面、曲率和细节是美术表达。图像不能用于测量、认定几何吻合、验证工程性能或替代原生导出。工程分支的 `/studio` 不加载这些 PNG。

控件、标注、图表、机构简图和交互状态均由 [plates.js](plates.js) 等代码绘制或控制。图像生成具有随机性，复现当前画面请直接使用目录中固定的三个资源。以下为每次生成所用的完整提示词。

## 后斜视 · [rear.png](art/rear.png)

以项目展示的后斜视图 `ring-final/orbit-140.png` 为构图参考，生成银色车身。

```text
Use case: stylized-concept. Create a polished high-end automotive industrial design visualization for a car design tool's viewport, using the supplied ORIGINAL UNBRANDED fastback as the reference for identity, camera angle and proportions. This is an art direction study of the surface finish. One complete isolated vehicle only, on transparent alpha, no matte, no grid, no floor rectangle, no text or diagram or UI, no brand markings, no rear plate. Wide landscape composition about 2:1. Car large, centered, full silhouette with both bumpers and tires completely visible, 5 percent clear margin all around. Rear three-quarter view with nose on the left and tail on the RIGHT as in the supplied reference, eye level just above the rear deck. Preserve the long arched fastback glasshouse, graceful gently dropping roofline, sculpted muscular shoulder, small tapered trunk lip, two separate dark slim horizontal lacquer red tail light blades with body color gap between them and twin exhaust, four dark turbine five split-spoke alloy wheels. Refine the source's faceted surfaces into a professionally milled clay-prototype finish, with precise shut lines, beautiful frosted liquid titanium silver body, subtle cool metallic shadows, very dark tinted windows, crisp softbox streaks along the shoulder highlighting form, satin charcoal diffuser. Sophisticated neutral high-contrast studio lighting, photographic CGI design studio quality, grounded contact occlusion only just under tires, even soft light and quiet highlights. Do not depict any known make or model. No other objects, letters, icon, lettering or numbers.
```

## 正侧视 · [side.png](art/side.png)

以生成的银色后斜视和项目展示的 `ring-final/side.png` 为参考。

```text
Use case: identity-preserve. Asset for a high-fidelity car-design editor. Create the true orthographic SIDE profile asset matching the exact original unbranded liquid silver prototype in the first reference. The second reference is the actual project 3D model for camera angle, showing the nose facing RIGHT, trunk on the LEFT. Lock the camera perpendicular to the flank and at door-handle height. Both wheels are exact circles, level and parallel, both tires at the same height. No perspective, no wheel steering, absolutely no glimpse of the front or rear fascias. Wide 2.7:1 isolated asset. The complete vehicle shape fits the canvas, taking 92% width with padding at either end. Preserve its graceful long arc of the fastback roof, elegant silver sculpted doors and fenders, dark tinted glass, high black rocker trim, tiny red lamp at left, subtle ducktail, circular metallic wing mirror, dark five split-spoke turbine wheels. Precise, realistic industrial design visualization, beautifully lit with long uninterrupted neutral studio strip highlights. Alpha transparency everywhere outside the vehicle including under it. No drop shadow, no backdrop, no grid or floor, no text, no branding, no people, no logos, no UI, no watermark.
```

## 前斜视 · [front.png](art/front.png)

以生成的银色后斜视和项目展示的 `ring-final/hero.png` 为参考，演示赤铜色漆面。

```text
Use case: identity-preserve. Make a single photorealistic 3D product render asset of this same original unbranded sculpted four-door fastback in unmistakably rich vermilion burnt-orange pearl paint, this time viewed in front three-quarter as in the second image, nose to the RIGHT, camera near headlight height. Image 1 is the identity and materials reference. Image 2 is unpolished geometry reference for the front, preserve its graphic paired thin rectangular headlights with smoky glass, minimalist closed upper nose with no emblem, dark lower air intake, smooth long hood and high arched tapering roof. Keep beautiful precise shut lines, matching black lower side skirts, round mirrors, same metallic charcoal paired-spoke wheels and dark windows, softbox reflections. Absolutely refined lighting by an automotive design photographer. Transparent alpha everywhere outside the vehicle. Isolated cutout, all four corners and wheels included, centered car occupies 91% of landscape canvas, 2:1 image, clear margins, only a very subtle ground shadow directly below wheels. No numberplate, letters, text or manufacturer markings, no ground, no other objects, no grid or UI.
```

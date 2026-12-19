/* ============================================================================
 * gestureUI 接口桩（前端组员二照此实现）
 *
 * 把本文件里的 window.gestureUI 对象完整搬进你的 webui/ 页面脚本，
 * 保留全部方法名与参数签名，只改每个方法"内部怎么更新 DOM/播放器"。
 * 组长会在 Qt 侧用 page().runJavaScript("gestureUI.setState(...)") 调用它。
 *
 * 契约结构见 CONTRACT.md 契约 C，字段不可增删。
 * ==========================================================================*/
(function () {
  "use strict";

  window.gestureUI = {
    /* state = {page:int, scene:str, playing:bool, muted:bool,
     *          volume:int, rate:float, timerRunning:bool, timerSec:float} */
    setState: function (state) {
      // TODO(前端): 更新右侧被控场景显示
      //  - 页码 / 总页数：state.page
      //  - 场景名：state.scene
      //  - 播放状态：state.playing
      //  - 音量/静音：state.volume / state.muted
      //  - 倍速：state.rate
      //  - 计时：state.timerRunning / state.timerSec
      console.log("[gestureUI.setState]", state);
    },

    /* hud = {primary:str, secondary:str, action:str,
     *        protect:str, fps:float} —— protect 直接显示防误触状态字符串 */
    setHud: function (hud) {
      // TODO(前端): 更新顶部状态栏（主手势 / 确认手 / 最近动作 / 防误触 / FPS）
      console.log("[gestureUI.setHud]", hud);
    },

    /* 播放器控制：前端可基于现有 player.html 的 JS 函数扩展 */
    togglePlay: function () { /* TODO: 播放/暂停切换 */ },
    seek: function (delta) { /* TODO: 快进/后退 delta 秒 */ },
    setVolume: function (value) { /* TODO: value 为 0~100 */ },
    setRate: function (value) { /* TODO: value 如 0.5 / 1.0 / 1.5 */ },
    loadVideo: function (url) { /* TODO: 加载本地视频（app:// 或 file://） */ }
  };

  /* 页面加载完成后可主动通知 Qt："我已就绪"（可选，便于组长控制注入时机） */
  window.dispatchEvent(new Event("gestureUIReady"));
})();

// Screens and states for the POLISH Step 0 screenshot harness. Each entry:
//   name  file name (no extension)    ref   closest reference frame in docs/parity/reference/chatgpt/ ("" if none)
//   query extra URL query for the mock  arg   JSON value passed to steps
//   steps async (h, arg) => {}, run in the page with tools/qa/qa_helpers.js. Steps are serialised, so they may use
//         only h, arg and page globals (no closures). A step may set window.__qaHover = [x, y] (driver moves the real
//         mouse there) or window.__qaDrag = [[[x,y],...],...] (driver draws those strokes with real mouse input).
// Steps click controls only by accessible name.

// Settings nav labels as shown (section keys differ: Chat -> "Models & chat", Email -> "Email account", ...).
const SETTINGS = ["Models & chat", "Models", "Compute & memory", "Voice input", "Read aloud", "Memory", "Image generation", "Enhancement", "Email account", "Internet & privacy", "Appearance", "Backup & recovery"];
const KNOWLEDGE = ["Sources", "Research", "Memory", "References", "Web search setup"];
const slug = (s) => s.toLowerCase().replace(/&/g, "and").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
// The mock opens its markdown fixture chat (code block, table, list) on load, so chat screens start from the load view.

export const SCREENS = [
  { name: "home_empty", ref: "01_home_sidebar_rail.jpg", steps: (h) => h.home() },
  ...[["create_image", "Create image", "08_create_image_chip_template_strip.jpg"], ["web_search", "Web search", "06_web_search_chip_in_composer.jpg"], ["project", "Work in a project", "02_composer_plus_menu.jpg"], ["ask_files", "Ask your files", "02_composer_plus_menu.jpg"], ["read_aloud", "Read answers aloud", "02_composer_plus_menu.jpg"]]
    .map(([n, item, ref]) => ({ name: "home_chip_" + n, ref, arg: item, steps: (h, a) => h.plusPick(a) })),
  { name: "menu_plus", ref: "02_composer_plus_menu.jpg", steps: async (h) => { await h.home(); await h.click("Add files and tools"); } },
  { name: "menu_effort", ref: "04_composer_effort_tooltip.jpg", steps: async (h) => { await h.home(); await h.click(/^Thinking effort/); } },
  { name: "menu_model", ref: "33_header_right_controls.jpg", steps: async (h) => { await h.home(); await h.click(/^Current model/); } },
  { name: "popover_status", ref: "33_header_right_controls.jpg", steps: async (h) => { await h.home(); await h.click(/^Local runtime/); } },
  { name: "menu_profile", ref: "21_profile_menu.jpg", steps: async (h) => { await h.home(); await h.click("Profile and settings"); } },
  { name: "menu_header_more", ref: "33_header_right_controls.jpg", steps: async (h) => { await h.home(); await h.click("Workspace actions"); } },
  { name: "chat_markdown", ref: "", steps: async (h) => { await h.until(() => document.querySelector(".message-row"), 5000, "fixture messages"); } },
  { name: "chat_streaming", ref: "", steps: async (h) => { await h.home(); await h.sendInEmptyChat("QA harness streaming sample"); await h.wait(700); } },
  { name: "chat_message_hover", ref: "", steps: async (h) => { await h.until(() => document.querySelector(".message-row"), 5000, "fixture messages"); const rows = [...document.querySelectorAll(".message-row")]; const row = rows[rows.length - 1]; row?.scrollIntoView({ block: "center" }); await h.wait(200); if (row) h.hoverAt(row); } },
  { name: "menu_regenerate", ref: "", steps: async (h) => { await h.until(() => document.querySelector(".message-row"), 5000, "fixture messages"); await h.click("Regenerate response", { any: true }); } },
  { name: "chat_temporary", ref: "34_temporary_chat.jpg", steps: async (h) => { await h.home(); await h.click(/^Temporary chat/); } },
  { name: "images_explore", ref: "09_images_trending.jpg", arg: "Explore", steps: (h, a) => h.images(a) },
  { name: "images_templates", ref: "11_images_templates.jpg", arg: "Templates", steps: (h, a) => h.images(a) },
  { name: "images_my_images", ref: "12_images_my_images_references.jpg", arg: "My images", steps: (h, a) => h.images(a) },
  { name: "images_style_selected", ref: "09_images_trending.jpg", steps: async (h) => { await h.images("Explore"); await h.click(/^Watercolour/); } },
  { name: "images_generating", ref: "08_create_image_chip_template_strip.jpg", steps: async (h) => { await h.plusPick("Create image"); await h.sendInEmptyChat("QA harness lighthouse at dusk"); await h.wait(700); } },
  { name: "editor_select_mask", ref: "12_images_my_images_references.jpg", steps: async (h) => {
      await h.images("My images"); await h.click("Edit image", { settle: 800 }); await h.click("Select & edit");
      const c = document.querySelector("canvas.image-editor-mask"); if (!c) return; const r = c.getBoundingClientRect();
      window.__qaDrag = [0, 1, 2].map((s) => Array.from({ length: 24 }, (_, i) => [r.left + r.width * (0.25 + i * 0.02), r.top + r.height * (0.35 + s * 0.08 + Math.sin(i / 4) * 0.03)]));
    } },
  { name: "editor_whole_image", ref: "12_images_my_images_references.jpg", steps: async (h) => { await h.images("My images"); await h.click("Edit image", { settle: 800 }); await h.click("Edit whole image"); } },
  { name: "images_lightbox", ref: "12_images_my_images_references.jpg", steps: async (h) => { await h.images("My images"); const tile = await h.until(() => document.querySelector("#main-content .my-image-open"), 5000, "image tile"); tile.click(); await h.wait(600); } },
  { name: "library_grid", ref: "16_library_all_folders_items.jpg", steps: (h) => h.rail("Library") },
  { name: "library_documents", ref: "16_library_all_folders_items.jpg", steps: async (h) => { await h.rail("Library"); await h.click("Documents", { settle: 600 }); } },
  { name: "library_context_menu", ref: "17_library_item_context_menu.jpg", steps: async (h) => { await h.rail("Library"); await h.click(/^Actions for /); } },
  { name: "projects_one", ref: "20_projects_list.jpg", steps: (h) => h.rail("Projects") },
  { name: "projects_empty", ref: "20_projects_list.jpg", query: "&empty", steps: (h) => h.rail("Projects") },
  ...KNOWLEDGE.map((tab) => ({ name: "knowledge_" + slug(tab), ref: "15_library_suggested.jpg", arg: tab, steps: async (h, a) => { await h.rail("Knowledge"); await h.click(a, { settle: 500 }); } })),
  { name: "assistant", ref: "13_scheduled_tasks_home.jpg", steps: (h) => h.rail("Assistant") },
  ...SETTINGS.flatMap((s, i) => [
    { name: "settings_" + slug(s) + "_top", ref: i === 0 ? "22_settings_general.jpg" : i === 10 ? "24_settings_personalization_top.jpg" : "26_settings_configuration.jpg", arg: s, steps: (h, a) => h.settings(a) },
    { name: "settings_" + slug(s) + "_bottom", ref: i === 0 ? "23_settings_general_nav_scrolled.jpg" : i === 10 ? "25_settings_personalization_style.jpg" : "26_settings_configuration.jpg", arg: s, steps: (h, a) => h.settings(a, true) },
  ]),
  { name: "empty_recents", ref: "01_home_sidebar_rail.jpg", query: "&empty", steps: (h) => h.home() },
  { name: "empty_my_images", ref: "12_images_my_images_references.jpg", query: "&empty", arg: "My images", steps: (h, a) => h.images(a) },
  { name: "empty_library", ref: "15_library_suggested.jpg", query: "&empty", steps: (h) => h.rail("Library") },
  { name: "toast_undo_delete", ref: "", steps: async (h) => { await h.rail("Home"); await h.click("Actions for Local research 3", { settle: 400, any: true }); await h.click("Move to Recently deleted", { sel: "[role=menuitem]", settle: 700 }); } },
];
// Not yet reachable in the mock (listed in the index as "not captured"): error states (shared ErrorState is Step 2 work).
export const NOT_CAPTURED = ["error states (view failure, bridge failure)"];

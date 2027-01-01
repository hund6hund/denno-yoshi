// "余師で開く" in the menu of an item or a tab: hands the PDF to the reader on this computer, in its own window.
// Reads from Zotero only. HOME is put in by build.py.
const HOME = "@HOME@", APP = "@APP@", VIEWER = "http://127.0.0.1:18083", FTL = "taiyaku-reader.ftl";
let menus = [], busy = false;

const isPDF = item => !!item?.isPDFAttachment?.() || !!item?.isEPUBAttachment?.();
const hasPDF = item => isPDF(item) || !!item?.isRegularItem?.() && Zotero.Items.get(item.getAttachments()).some(isPDF);
async function thePDF(item) {
  if (isPDF(item)) return item;
  const all = (await item.getBestAttachments()).filter(isPDF);
  return all.find(a => a.isPDFAttachment()) || all[0]; // the EPUB of an item that has both: from the EPUB itself
}
async function answers(url) { try { await fetch(url, { cache: "no-store" }); return true; } catch (e) { return false; } }
function start(file, ...args) { // its own small window, minimised, as if started by hand
  Zotero.Utilities.Internal.exec("C:\\Windows\\System32\\cmd.exe", ["/c", "start", "/min", HOME + "\\" + file, ...args]).catch(e => Zotero.logError(e));
}
async function ready() {
  if (await answers(VIEWER + "/ping")) return;
  if (APP) Zotero.Utilities.Internal.exec(APP, APP.endsWith("pythonw.exe") ? [HOME + "\\viewer\\app.py"] : []).catch(e => Zotero.logError(e)); // installed: a program of its own
  else start("viewer\\start-viewer.cmd"); // the window starts PLaMo itself when it is needed
  for (let n = 0; n < 60; n++) { await Zotero.Promise.delay(500); if (await answers(VIEWER + "/ping")) return; }
  throw new Error("余師の窓が開きませんでした。" + (APP ? "電脳余師" : HOME + "\\viewer\\start-viewer.cmd") + " を開いて確かめてください。");
}
async function send(data) {
  const r = await fetch(VIEWER + "/zotero", { method: "POST", headers: { "X-Reader": "1" }, body: JSON.stringify(data) }), a = await r.json();
  if (!r.ok) throw new Error(a.error || "HTTP " + r.status);
  return a;
}
function askPart(window, ask) {
  const value = { value: ask.last };
  const ok = Services.prompt.prompt(window, "余師で開く", `このPDFは全${ask.total}枚です。読む部分は、PDFの何枚目から何枚目までですか（例 230-270、一度に${ask.most}枚まで）。`, value, null, {});
  return ok ? value.value.trim() : "";
}
async function open(item, window) {
  if (busy) return;
  busy = true;
  const note = new Zotero.ProgressWindow({ window, closeOnClick: true });
  const say = (text, close) => { note.addDescription(text); if (close) note.startCloseTimer(close); };
  try {
    note.changeHeadline("余師で開く"); note.show();
    const pdf = await thePDF(item), path = pdf && await pdf.getFilePathAsync();
    if (!path) return say((pdf?.isEPUBAttachment?.() ? "EPUB" : "PDF") + "がこのパソコンにありません。", 6000);
    const top = pdf.parentItem || pdf, about = { path, key: pdf.key, library: pdf.libraryID, creator: top.getField("firstCreator") || "", year: top.getField("year") || "", title: top.getField("title") || pdf.getField("title") };
    say("読み取っています…（初めての論文は少しかかります）");
    await ready();
    let answer = await send(about);
    while (answer.ask) {
      const pages = askPart(window, answer.ask), last = answer.ask;
      if (!pages) return note.close();
      answer = await send({ ...about, pages });
      if (answer.say) { Services.prompt.alert(window, "余師で開く", answer.say); answer = { ask: { ...last, last: pages } }; }
    }
    if (answer.say) return say(answer.say, 9000);
    note.close();
    return answer.paper;
  } catch (e) { Zotero.logError(e); say("開けませんでした：" + e.message, 12000); }
  finally { busy = false; }
}

function onMainWindowLoad({ window }) { window.MozXULElement.insertFTLIfNeeded(FTL); }
function onMainWindowUnload({ window }) { window.document.querySelector(`link[href="${FTL}"]`)?.remove(); }
function install() {}
function uninstall() {}
async function startup({ id }) {
  await Zotero.initializationPromise;
  for (const window of Zotero.getMainWindows()) onMainWindowLoad({ window });
  for (const target of ["main/library/item", "main/tab"]) menus.push(Zotero.MenuManager.registerMenu({
    menuID: "taiyaku-reader-" + target.replaceAll("/", "-"), pluginID: id, target,
    menus: [{ menuType: "menuitem", l10nID: "taiyaku-reader-window",
      onShowing: (event, c) => c.setVisible(c.items?.length === 1 && hasPDF(c.items[0])),
      onCommand: (event, c) => { open(c.items[0], event.target.ownerDocument.defaultView); } }],
  }));
}
function shutdown() {
  for (const m of menus) if (m) Zotero.MenuManager.unregisterMenu(m);
  menus = [];
  for (const window of Zotero.getMainWindows()) onMainWindowUnload({ window });
}

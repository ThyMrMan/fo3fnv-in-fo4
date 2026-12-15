package
{
   import f3nv.crafting.Recipes;
   import f3ui.Bridge;
   import f3ui.Draw;
   import f3ui.HintBar;
   import f3ui.Host;
   import f3ui.Input;
   import f3ui.Modal;
   import f3ui.ScrollList;
   import f3ui.Text;
   import f3ui.Theme;
   import flash.display.MovieClip;
   import flash.display.Sprite;
   import flash.events.Event;
   import flash.text.TextField;

   // FNV's recipe menu (F3NV_RecipeMenu.psc opens it through F4SE and calls Open and Select by UI.Invoke), laid out
   // as FNV's recipe_menu.xml: on the left the recipe list under its sub-category, the arrows cycling them (the
   // first is every recipe); on the right "Made at" and the station, the skill requirement, and the ingredients with
   // what the player holds. Accept asks how many when more than one can be made, then sends F3NV_RecipeCraft.
   // See docs/fork/fo4_crafting_plan.md#built
   public class F3NV_RecipeMenu extends MovieClip
   {
      public static const WIDTH:Number = 1280;
      public static const HEIGHT:Number = 720;
      // Texts' places (F3NV_RecipeMenu.psc's Texts, the build's crafting.TEXTS).
      private static const RECIPES:int = 0;
      private static const MADE_AT:int = 1;
      private static const SKILL:int = 2;
      private static const INGREDIENTS:int = 3;
      private static const ACCEPT:int = 4;
      private static const EXIT:int = 5;
      private static const HOW_MANY:int = 6;
      private static const CANCEL:int = 7;
      private static const LEFT_X:Number = 60;
      private static const RIGHT_X:Number = 680;
      private static const TOP:Number = 50;
      private static const PANEL_WIDTH:Number = 540;
      private static const PANEL_HEIGHT:Number = 600;
      private static const DIM:Number = 0.45;
      private static const STEP:int = 10;

      private var bridge:Bridge = new Bridge();
      private var input:Input;
      private var hints:HintBar;
      private var screen:Sprite;
      private var list:ScrollList;
      private var modal:Modal;
      private var recipes:Recipes = new Recipes(0, [], [], [], [], [], 0, [], []);
      private var texts:Array = ["RECIPES", "Made at ...", "Skill Requirement", "Ingredients", "Accept", "Exit",
                                 "How many?", "Cancel"];
      private var station:String = "";
      private var tab:int = -1;
      private var listedNow:Array = [];
      private var title:TextField;
      private var stationText:TextField;
      private var skillText:TextField;
      private var ingredientBox:Sprite;
      private var quantityText:TextField;
      private var quantity:int = 1;
      private var quantityMost:int = 1;
      private var quantityFor:int = -1;
      private var busy:Boolean = true;
      private var opened:Boolean = false;

      public function F3NV_RecipeMenu()
      {
         super();
         var back:Sprite = new Sprite();
         back.graphics.beginFill(0, 0.85);
         back.graphics.drawRect(0, 0, WIDTH, HEIGHT);
         back.graphics.endFill();
         addChild(back);
         addEventListener(Event.ADDED_TO_STAGE, onStage);
      }

      // F4SE hands the menu its f4se object (SendExternalEvent).
      public function onF4SEObjCreated(codeObject:Object) : void
      {
         bridge.f4se = codeObject;
         send("F3NV_RecipeLog", "menu ready");
      }

      // The category's recipes (F3NV_RecipeMenu.psc's Send): see Recipes for the lists; `fresh` on the menu's
      // opening (every recipe shown, the opening key ignored), not after a craft.
      public function Open(stationName:String, words:Array, count:int, names:Array, tabs:Array, skills:Array,
                           flags:Array, needs:Array, formCount:int, heldNames:Array, held:Array,
                           fresh:Boolean) : void
      {
         if (fresh)
         {
            tab = -1;
            opened = false;
         }
         station = stationName;
         texts = Bridge.plain(words);
         recipes = new Recipes(count, Bridge.plain(names), Bridge.plain(tabs), Bridge.plain(skills),
                               Bridge.plain(flags), Bridge.plain(needs), formCount, Bridge.plain(heldNames),
                               Bridge.plain(held));
         Theme.fromHud(bridge.natives("F3NV"));
         build();
         if (!opened && input != null)
         {
            input.open();
            opened = true;
         }
         busy = false;
         showList(0);
      }

      // Select recipe `pick` (its place in Open's lists) when the list shows it.
      public function Select(pick:int) : void
      {
         var at:int = listedNow.indexOf(pick);
         if (at >= 0)
         {
            list.show(rows(), at);
         }
      }

      // FO4's menu input as actions (Input).
      public function ProcessUserEvent(control:String, down:Boolean) : Boolean
      {
         return input != null && input.control(control, down);
      }

      // The game's input device, when it says.
      public function SetPlatform(platform:uint, ps3Switch:Boolean) : void
      {
         if (input != null)
         {
            input.setPlatform(platform);
         }
      }

      private function onStage(e:Event) : void
      {
         input = new Input(stage, onAction);
         input.log = function(text:String) : void { send("F3NV_RecipeLog", text); };
         hints = new HintBar(input);
         hints.x = LEFT_X;
         hints.y = HEIGHT - 40;
         addChild(hints);
         Host.focus(this);
      }

      // The two panels, their labels, the list and the quantity pop-up, drawn afresh in the HUD color.
      private function build() : void
      {
         if (screen != null)
         {
            removeChild(screen);
         }
         screen = new Sprite();
         addChildAt(screen, 1);
         Draw.panel(screen, LEFT_X, TOP, PANEL_WIDTH, PANEL_HEIGHT, 0.5);
         Draw.panel(screen, RIGHT_X, TOP, PANEL_WIDTH, PANEL_HEIGHT, 0.5);
         title = Text.label(screen, LEFT_X + 20, TOP + 12, 26);
         list = new ScrollList();
         list.rows = 16;
         list.listWidth = PANEL_WIDTH - 20;
         list.line = 32;
         list.x = LEFT_X + 10;
         list.y = TOP + 60;
         list.onPick = onPick;
         list.onDraw = details;
         screen.addChild(list);
         Text.show(Text.label(screen, RIGHT_X + 20, TOP + 12, 26), String(texts[MADE_AT]));
         stationText = Text.label(screen, RIGHT_X + 40, TOP + 52, 22);
         Text.show(Text.label(screen, RIGHT_X + 20, TOP + 110, 26), String(texts[SKILL]));
         skillText = Text.label(screen, RIGHT_X + 40, TOP + 150, 22);
         Text.show(Text.label(screen, RIGHT_X + 20, TOP + 208, 26), String(texts[INGREDIENTS]));
         ingredientBox = new Sprite();
         ingredientBox.x = RIGHT_X + 40;
         ingredientBox.y = TOP + 250;
         screen.addChild(ingredientBox);
         modal = new Modal();
         modal.fade = 0.5;
         modal.x = (WIDTH - 400) / 2;
         modal.y = (HEIGHT - 150) / 2;
         modal.handler = onQuantity;
         modal.onClose = details;
         screen.addChild(modal);
      }

      // The list under the current sub-category, `selected` selected; the title names it, with arrows when there
      // are sub-categories to cycle.
      private function showList(selected:int) : void
      {
         var tabs:Array = recipes.tabList();
         tab = tab < tabs.length ? tab : -1;
         var name:String = String(tab < 0 ? texts[RECIPES] : tabs[tab]).toUpperCase();
         Text.show(title, tabs.length > 0 ? "<  " + name + "  >" : name);
         listedNow = recipes.listed(tab < 0 ? "" : tabs[tab]);
         list.show(rows(), selected);
      }

      // The list's rows: each listed recipe's name, dim when it cannot be made now.
      private function rows() : Array
      {
         var out:Array = [];
         for each (var i:int in listedNow)
         {
            out.push({text: recipes.names[i], dim: recipes.most(i) == 0});
         }
         return out;
      }

      // The selected recipe's side: the station, its skill requirement (dim when not met) and its ingredients, each
      // "name (held/needed)" and dim when short; the hints.
      private function details() : void
      {
         if (modal == null || modal.isOpen)
         {
            return;
         }
         while (ingredientBox.numChildren > 0)
         {
            ingredientBox.removeChildAt(0);
         }
         var i:int = listedNow.length > 0 ? listedNow[list.selected] : -1;
         Text.show(stationText, station);
         Text.show(skillText, i >= 0 ? String(recipes.skills[i]) : "");
         skillText.alpha = i >= 0 && !(recipes.flags[i] & Recipes.SKILLED) ? DIM : 1;
         var y:Number = 0;
         for each (var line:Array in i >= 0 ? recipes.ingredients(i) : [])
         {
            var field:TextField = Text.label(ingredientBox, 0, y, 22);
            Text.show(field, line[0] + " (" + line[1] + "/" + line[2] + ")");
            field.alpha = line[1] < line[2] ? DIM : 1;
            y += 32;
         }
         var shown:Array = i >= 0 && recipes.most(i) > 0 ? [[Input.ACCEPT, texts[ACCEPT]]] : [];
         shown.push([Input.BACK, texts[EXIT]]);
         if (recipes.tabList().length > 0)
         {
            shown.push([[Input.PREV, Input.NEXT], texts[RECIPES]]);
         }
         hints.show(shown);
      }

      // One action: the quantity pop-up's while it is open; Back closes, the arrows and shoulders cycle the
      // sub-categories, the rest go to the list. Nothing while a craft is being made.
      private function onAction(action:String, digit:int) : Boolean
      {
         if (modal != null && modal.isOpen)
         {
            return modal.action(action, digit);
         }
         if (action == Input.BACK)
         {
            send("F3NV_RecipeClose");
            return true;
         }
         if (busy || list == null)
         {
            return true;
         }
         var by:int = action == Input.PREV || action == Input.LEFT ? -1 : action == Input.NEXT || action == Input.RIGHT ? 1 : 0;
         if (by != 0)
         {
            var count:int = recipes.tabList().length + 1;
            tab = (tab + 1 + by + count) % count - 1;
            showList(0);
            return true;
         }
         return list.action(action, digit);
      }

      // A recipe picked: made once at once when only one can be, else the quantity pop-up.
      private function onPick(index:int) : void
      {
         var i:int = listedNow[index];
         var most:int = recipes.most(i);
         if (most == 1)
         {
            craft(i, 1);
         }
         else if (most > 1)
         {
            quantityFor = i;
            quantityMost = most;
            quantity = 1;
            var body:Sprite = new Sprite();
            Text.show(Text.label(body, 20, 16, 26), String(texts[HOW_MANY]));
            quantityText = Text.label(body, 20, 70, 26);
            modal.open(body, 400, 150);
            showQuantity();
            hints.show([[Input.ACCEPT, texts[ACCEPT]], [[Input.LEFT, Input.RIGHT], String(quantity)],
                        [Input.BACK, texts[CANCEL]]]);
         }
      }

      // The pop-up's input: Left and Right (Down and Up) change the quantity by one, the shoulders by STEP, within
      // 1 and the most; Accept makes it.
      private function onQuantity(action:String, digit:int) : Boolean
      {
         var by:Object = {left: -1, down: -1, right: 1, up: 1, prev: -STEP, next: STEP};
         if (action in by)
         {
            quantity = Math.max(1, Math.min(quantityMost, quantity + by[action]));
            showQuantity();
         }
         else if (action == Input.ACCEPT)
         {
            modal.close();
            craft(quantityFor, quantity);
         }
         return true;
      }

      private function showQuantity() : void
      {
         Text.show(quantityText, "<  " + quantity + " / " + quantityMost + "  >");
      }

      // Make recipe `i` `times` over (F3NV_RecipeMenu.psc answers with Open, the counts changed).
      private function craft(i:int, times:int) : void
      {
         busy = true;
         send("F3NV_RecipeCraft", i, times);
      }

      private function send(event:String, ... args) : void
      {
         bridge.send.apply(null, [event].concat(args));
      }
   }
}

package
{
   import f3ui.Bridge;
   import f3ui.HintBar;
   import f3ui.Host;
   import f3ui.Input;
   import f3ui.Text;
   import f3ui.Theme;
   import flash.display.MovieClip;
   import flash.display.Sprite;
   import flash.events.Event;
   import flash.events.MouseEvent;
   import flash.text.TextField;

   // FNV's companion wheel (F3NV_CompanionWheel.psc opens it through F4SE and calls Open by CRUI_Framework.Invoke):
   // its buttons round a ring, in FNV's order from the top, clockwise; in the middle the title, the companion's
   // name and what the highlighted button shows (the weapon, the carried weight, the health and stimpaks).
   // Picking a button sends F3NV_WheelPick (its index); Back sends F3NV_WheelClose. The script answers a pick that
   // keeps the wheel open with Open again, its labels turned.
   // See docs/fork/fo4_pipeline.md#companion-wheel
   public class F3NV_CompanionWheel extends MovieClip
   {
      public static const WIDTH:Number = 1280;
      public static const HEIGHT:Number = 720;
      private static const CENTER_X:Number = 640;
      private static const CENTER_Y:Number = 350;
      private static const RING:Number = 235;
      private static const HUB:Number = 130;
      private static const BUTTON_WIDTH:Number = 250;
      private static const BUTTON_HEIGHT:Number = 54;
      private static const DIM:Number = 0.45;

      private var bridge:Bridge = new Bridge();
      private var input:Input;
      private var hints:HintBar;
      private var screen:Sprite;
      private var buttons:Array = [];
      private var labels:Array = [];
      private var notes:Array = [];
      private var dims:Array = [];
      private var words:Array = ["Companion Commands", "", "Select", "Exit"];
      private var selected:int = 0;
      private var noteText:TextField;
      private var opened:Boolean = false;

      public function F3NV_CompanionWheel()
      {
         super();
         addEventListener(Event.ADDED_TO_STAGE, onStage);
      }

      // F4SE hands the menu its f4se object (SendExternalEvent).
      public function onF4SEObjCreated(codeObject:Object) : void
      {
         bridge.f4se = codeObject;
      }

      // The wheel for one companion: `texts` (title, name, the accept and back hints), each button's label, note and
      // whether it is dim (nothing it can do now), button `pick` highlighted; again after a pick, labels turned.
      public function Open(texts:Array, labelList:Array, noteList:Array, dimList:Array, pick:int) : void
      {
         words = Bridge.plain(texts);
         labels = Bridge.plain(labelList);
         notes = Bridge.plain(noteList);
         dims = Bridge.plain(dimList);
         selected = Math.max(0, Math.min(labels.length - 1, pick));
         Theme.fromHud(bridge.natives("F3NV"));
         build();
         if (!opened && input != null)
         {
            input.open();
            opened = true;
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
         hints = new HintBar(input);
         hints.x = CENTER_X - 120;
         hints.y = HEIGHT - 50;
         addChild(hints);
         Host.focus(this);
      }

      // The ring, the hub and the buttons, drawn afresh in the HUD color.
      private function build() : void
      {
         if (screen != null)
         {
            removeChild(screen);
         }
         screen = new Sprite();
         addChildAt(screen, 0);
         screen.graphics.lineStyle(2, Theme.color, 0.6);
         screen.graphics.beginFill(0, 0.7);
         screen.graphics.drawCircle(CENTER_X, CENTER_Y, HUB);
         screen.graphics.endFill();
         centered(String(words[0]), CENTER_Y - 70, 22);
         centered(String(words[1]), CENTER_Y - 30, 26);
         noteText = centered("", CENTER_Y + 15, 20);
         buttons = [];
         for (var i:int = 0; i < labels.length; i++)
         {
            buttons.push(button(i));
         }
         highlight();
         hints.show([[Input.ACCEPT, words[2]], [Input.BACK, words[3]]]);
      }

      // A line of text `size` high centered on the hub at `y`.
      private function centered(text:String, y:Number, size:int) : TextField
      {
         var field:TextField = Text.field(size, "center");
         field.width = 2 * HUB - 20;
         field.height = size + 14;
         field.x = CENTER_X - HUB + 10;
         field.y = y;
         Text.show(field, text);
         screen.addChild(field);
         return field;
      }

      // Button `i` on the ring: index 0 at the top, the rest clockwise; mouse over highlights it, a click picks it.
      private function button(i:int) : Sprite
      {
         var angle:Number = 2 * Math.PI * i / labels.length - Math.PI / 2;
         var box:Sprite = new Sprite();
         box.x = CENTER_X + RING * Math.cos(angle) - BUTTON_WIDTH / 2;
         box.y = CENTER_Y + RING * Math.sin(angle) - BUTTON_HEIGHT / 2;
         var caption:TextField = Text.field(22, "center");
         caption.width = BUTTON_WIDTH;
         caption.height = BUTTON_HEIGHT - 12;
         caption.y = 12;
         Text.show(caption, String(labels[i]));
         box.addChild(caption);
         box.alpha = dims[i] ? DIM : 1;
         box.mouseChildren = false;
         box.buttonMode = true;
         box.addEventListener(MouseEvent.MOUSE_OVER, function(e:MouseEvent) : void { select(i); });
         box.addEventListener(MouseEvent.CLICK, function(e:MouseEvent) : void { pick(i); });
         screen.addChild(box);
         return box;
      }

      // Each button's box, the selected one filled; the hub shows its note.
      private function highlight() : void
      {
         for (var i:int = 0; i < buttons.length; i++)
         {
            var box:Sprite = buttons[i];
            box.graphics.clear();
            box.graphics.lineStyle(2, Theme.color);
            box.graphics.beginFill(i == selected ? Theme.color : 0, i == selected ? 0.35 : 0.7);
            box.graphics.drawRect(0, 0, BUTTON_WIDTH, BUTTON_HEIGHT);
            box.graphics.endFill();
         }
         Text.show(noteText, selected < notes.length ? String(notes[selected]) : "");
      }

      private function select(i:int) : void
      {
         selected = i;
         highlight();
      }

      // One action: Back closes; Left and Up turn the highlight back round the ring, Right and Down on; Accept or a
      // digit picks.
      private function onAction(action:String, digit:int) : Boolean
      {
         var count:int = labels.length;
         if (action == Input.BACK)
         {
            bridge.send("F3NV_WheelClose");
         }
         else if (count == 0)
         {
            return true;
         }
         else if (action == Input.LEFT || action == Input.UP || action == Input.PREV)
         {
            select((selected + count - 1) % count);
         }
         else if (action == Input.RIGHT || action == Input.DOWN || action == Input.NEXT)
         {
            select((selected + 1) % count);
         }
         else if (action == Input.ACCEPT)
         {
            pick(selected);
         }
         else if (action == Input.DIGIT && digit >= 0 && digit < count)
         {
            pick(digit);
         }
         return true;
      }

      private function pick(i:int) : void
      {
         select(i);
         bridge.send("F3NV_WheelPick", i);
      }
   }
}

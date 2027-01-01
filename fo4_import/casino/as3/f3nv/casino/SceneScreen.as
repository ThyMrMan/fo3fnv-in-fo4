package f3nv.casino
{
   import f3ui.Draw;
   import f3ui.Input;
   import f3ui.Text;
   import flash.display.DisplayObject;
   import flash.display.Sprite;
   import flash.events.Event;
   import flash.text.TextField;

   // The 3D table test: F3NV.dll draws FNV's blackjack table behind this screen, and Deal slides its next card out of
   // the deck. The movie's dark backdrop goes once the scene shows, and stays when it does not. Either way
   // `send("F3NV_CasinoScene", state)` tells Papyrus.
   // See docs/fork/fo4_casino_plan.md#phase-3d
   public class SceneScreen extends Sprite
   {
      // The first hand's cards: sequences Hand1_01 to Hand1_07 of the model the scene text names hand1.
      public static const CARDS:int = 7;
      // What F3NV.dll's SceneState answers.
      public static const LOADING:int = 0;
      public static const SHOWN:int = 1;
      public static const FAILED:int = 2;
      public static const STATES:Array = ["loading", "shown", "failed, see F3NV.log"];

      private var send:Function;
      private var dll:Object;
      private var backdrop:DisplayObject;
      private var status:TextField;
      private var state:int = LOADING;
      private var dealt:int = 0;

      public function SceneScreen(sender:Function, natives:Object, behind:DisplayObject)
      {
         super();
         send = sender;
         dll = natives;
         backdrop = behind;
      }

      // Papyrus's data (F3NV_Casino.Scene): the scene text and how bright its lights are (1: as FNV's).
      public function open(menu:String, text:String, light:Number) : void
      {
         status = Text.label(this, 40, 30, 24);
         Draw.button(this, "Deal", 40, 620, deal);
         if (dll == null || dll.SceneOpen == null)
         {
            status.text = "3D scene: needs the F3NV.dll with 3D scenes";
            send("F3NV_CasinoScene", FAILED);
            return;
         }
         status.text = "3D scene: " + STATES[LOADING];
         dll.SceneOpen(menu, text, light);
         addEventListener(Event.ENTER_FRAME, onFrame);
      }

      // Input's actions: Accept deals.
      public function control(action:String) : Boolean
      {
         if (action == Input.ACCEPT)
         {
            deal();
         }
         return action == Input.ACCEPT;
      }

      private function deal(e:Event = null) : void
      {
         if (state == SHOWN && dealt < CARDS)
         {
            dealt++;
            dll.ScenePlay("hand1", "Hand1_0" + dealt);
         }
      }

      // Until the scene shows or fails.
      private function onFrame(e:Event) : void
      {
         state = dll.SceneState();
         if (state != LOADING)
         {
            removeEventListener(Event.ENTER_FRAME, onFrame);
            backdrop.visible = state != SHOWN;
            status.text = "3D scene: " + STATES[state];
            send("F3NV_CasinoScene", state);
         }
      }
   }
}

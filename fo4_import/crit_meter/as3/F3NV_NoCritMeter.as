package
{
   import flash.display.DisplayObjectContainer;
   import flash.display.MovieClip;
   import flash.display.Shape;
   import flash.events.Event;
   import flash.geom.Rectangle;

   // Our movie in the HUD (CleanroomUI.dll loads it, Menus\F3NV.ini): FO4's V.A.T.S. critical meter
   // (BottomCenterGroup_mc.CritMeter_mc) kept hidden, since criticals are FNV's random roll. The engine sets the
   // meter's visible and alpha itself, so it is hidden as Cleanroom UI's Look hides a part: a mask covering a tenth
   // of a pixel inside it (hider), put back each frame when it is gone. It takes no input.
   // See docs/fork/fo4_pipeline.md#crit-meter
   public class F3NV_NoCritMeter extends MovieClip
   {
      private static const GROUP:String = "BottomCenterGroup_mc";
      private static const METER:String = "CritMeter_mc";
      private static const MASK_SIDE:Number = 0.1;
      private var hud:Object;
      private var hider:Shape;

      public function F3NV_NoCritMeter()
      {
         super();
         mouseEnabled = false;
         mouseChildren = false;
         addEventListener(Event.ADDED_TO_STAGE, onStage);
      }

      private function onStage(e:Event) : void
      {
         hud = stage.getChildAt(0);
         addEventListener(Event.ENTER_FRAME, onFrame);
      }

      // The meter keeps our hider; a HUD without the meter (another mod's HUDMenu.swf) is left alone.
      private function onFrame(e:Event) : void
      {
         var meter:DisplayObjectContainer = null;
         try
         {
            meter = hud[GROUP][METER] as DisplayObjectContainer;
         }
         catch (error:Error)
         {
            return;
         }
         if (meter == null || (hider != null && meter.mask == hider))
         {
            return;
         }
         if (hider == null || hider.parent != meter)
         {
            var corner:Rectangle = meter.getBounds(meter);
            hider = new Shape();
            hider.name = "F3NV_HideMask";
            hider.graphics.beginFill(0);
            hider.graphics.drawRect(corner.x, corner.y, MASK_SIDE, MASK_SIDE);
            hider.graphics.endFill();
            meter.addChild(hider);
         }
         meter.mask = hider;
      }
   }
}

package
{
   import f3nv.casino.Blackjack;
   import f3nv.casino.BlackjackScreen;
   import f3nv.casino.Caravan;
   import f3nv.casino.CaravanScreen;
   import f3nv.casino.Horseshoes;
   import f3nv.casino.HorseshoesScreen;
   import f3nv.casino.Rng;
   import f3nv.casino.Roulette;
   import f3nv.casino.RouletteScreen;
   import f3nv.casino.SceneScreen;
   import f3nv.casino.Slots;
   import f3nv.casino.SlotsScreen;
   import f3ui.Bridge;
   import f3ui.Draw;
   import f3ui.HintBar;
   import f3ui.Host;
   import f3ui.Images;
   import f3ui.Input;
   import f3ui.Text;
   import f3ui.Theme;
   import flash.display.Loader;
   import flash.display.LoaderInfo;
   import flash.display.MovieClip;
   import flash.display.Sprite;
   import flash.events.Event;
   import flash.text.TextField;

   // The casino menu's document class (F3NV_Casino.psc opens it through F4SE and calls these by UI.Invoke).
   // One screen at a time: the phase 0 spike, the 3D test or a game.
   // See docs/fork/fo4_casino_plan.md#design
   public class F3NV_Casino extends MovieClip
   {
      public static const MENU:String = "F3NV_Casino";
      public static const WIDTH:Number = 1280;
      public static const HEIGHT:Number = 720;
      // The spike screen's images, one every this many pixels across (four 256-pixel images fit).
      public static const SPIKE_STEP:Number = 300;

      private var bridge:Bridge = new Bridge();
      private var images:Images = new Images(bridge, MENU);
      private var back:Sprite = new Sprite();
      private var screen:Sprite;
      private var slots:SlotsScreen;
      private var roulette:RouletteScreen;
      private var blackjack:BlackjackScreen;
      private var caravan:CaravanScreen;
      private var horseshoes:HorseshoesScreen;
      private var scene:SceneScreen;
      private var statusText:TextField;
      private var pings:int = 0;
      private var input:Input;
      private var hints:HintBar;

      public function F3NV_Casino()
      {
         super();
         back.graphics.beginFill(0, 0.85);
         back.graphics.drawRect(0, 0, WIDTH, HEIGHT);
         back.graphics.endFill();
         addChild(back);
         addEventListener(Event.ADDED_TO_STAGE, onStage);
      }

      // F4SE hands the menu its f4se object (MountImage, SendExternalEvent).
      public function onF4SEObjCreated(codeObject:Object) : void
      {
         images.log = function(text:String) : void { send("F3NV_CasinoInput", text); };
         bridge.f4se = codeObject;
         send("F3NV_CasinoReady");
      }

      // Mount each texture path as `prefix<i>` (f3ui's Images): their img:// URLs, "" for one missing or not
      // mounted (logged).
      public function MountAll(paths:Array, prefix:String) : Array
      {
         var urls:Array = [];
         for (var i:int = 0; i < paths.length; i++)
         {
            urls.push(images.mount(paths[i], prefix + i));
         }
         return urls;
      }

      // Phase 0: a title and each texture of `paths` side by side (Images: missing ones are labeled), each
      // shown under its file name; the log says which loaded at what size.
      public function Spike(title:String, paths:Array) : void
      {
         newScreen([[Input.ACCEPT, "Ping"], [Input.BACK, "Close"]]);
         Text.label(screen, 40, 30, 32).text = title;
         statusText = Text.label(screen, 40, 80, 20);
         Draw.button(screen, "Ping", 40, 620, ping);
         Draw.button(screen, "Close", 260, 620, close);
         paths = Bridge.plain(paths);
         for (var i:int = 0; i < paths.length; i++)
         {
            var url:String = images.mount(paths[i], "F3NV_Spike" + i);
            var file:String = String(paths[i]).split("/").pop();
            Text.label(screen, 40 + i * SPIKE_STEP, 130, 16).text = file + (url != "" ? "" : " (missing)");
            send("F3NV_CasinoSpikeImage", paths[i] + (url != "" ? " mounted as " + url : " missing or not mounted"));
            images.show(screen, url, 40 + i * SPIKE_STEP, 160, 0, onImage);
         }
      }

      // The slot machine (F3NV_Casino.psc's OpenSlots): see SlotsScreen.open.
      public function OpenSlots(name:String, chips:int, low:int, high:int, earnings:int, luck:int, seed:uint,
                                stops:Array, symbols:Array, texts:Array) : void
      {
         newScreen(null);
         slots = new SlotsScreen(send, images);
         screen.addChild(slots);
         slots.open(name, chips, low, high, earnings, luck, seed, Bridge.plain(stops),
                    MountAll(Bridge.plain(symbols), "F3NV_Symbol"), Bridge.plain(texts));
         hints.show(slots.hints());
      }

      // The roulette table (F3NV_Casino.psc's OpenRoulette): see RouletteScreen.open.
      public function OpenRoulette(name:String, chips:int, low:int, high:int, earnings:int, luck:int, seed:uint,
                                   texts:Array) : void
      {
         newScreen(null);
         roulette = new RouletteScreen(send);
         screen.addChild(roulette);
         roulette.open(name, chips, low, high, earnings, luck, seed, Bridge.plain(texts));
         hints.show(roulette.hints());
      }

      // The blackjack table (F3NV_Casino.psc's OpenBlackjack): see BlackjackScreen.open.
      public function OpenBlackjack(name:String, chips:int, low:int, high:int, earnings:int, luck:int, seed:uint,
                                    decks:int, share:Number, payout:Number, stays:Boolean, backs:Array,
                                    texts:Array) : void
      {
         newScreen(null);
         blackjack = new BlackjackScreen(send);
         screen.addChild(blackjack);
         blackjack.open(name, chips, low, high, earnings, luck, seed, decks, share, payout, stays, Bridge.plain(backs),
                        Bridge.plain(texts), MountAll);
         hints.show(blackjack.hints());
      }

      // Caravan (F3NV_Casino.psc's OpenCaravanMenu): see CaravanScreen.open.
      public function OpenCaravan(name:String, funds:int, opponentFunds:int, share:Number, barter:int, mode:int,
                                  seed:uint, cards:Array, owned:Array, deck:Array, opponentDeck:Array, results:Array,
                                  texts:Array) : void
      {
         newScreen(null);
         caravan = new CaravanScreen(send);
         caravan.showHints = hints.show;
         screen.addChild(caravan);
         caravan.open(name, funds, opponentFunds, share, barter, mode, seed, Bridge.plain(cards), Bridge.plain(owned),
                      Bridge.plain(deck), Bridge.plain(opponentDeck), Bridge.plain(results), Bridge.plain(texts),
                      MountAll);
         hints.show(caravan.hints());
      }

      // Lucky Horseshoes (F3NV_Casino.psc's OpenHorseshoesMenu): see HorseshoesScreen.open.
      public function OpenHorseshoes(name:String, seed:uint, texts:Array) : void
      {
         newScreen(null);
         horseshoes = new HorseshoesScreen(send);
         screen.addChild(horseshoes);
         horseshoes.open(name, seed, Bridge.plain(texts));
         hints.show(horseshoes.hints());
      }

      // The 3D table test (F3NV_Casino.psc's Scene): see SceneScreen.open.
      public function OpenScene(text:String, light:Number) : void
      {
         newScreen([[Input.ACCEPT, "Deal"], [Input.BACK, "Close"]]);
         scene = new SceneScreen(send, bridge.natives("F3NV"), back);
         screen.addChild(scene);
         scene.open(MENU, text, light);
      }

      // Replay `spins` slot spins per seed at `luck` on FNV's default reel and log them, then the roulette results
      // and spot table, the blackjack rounds, Caravan and Lucky Horseshoes games: the lines tests/casino/model.py's
      // slot_trace, roulette.py's roulette_trace, blackjack.py's blackjack_trace, caravan.py's caravan_trace and
      // horseshoes.py's horseshoes_trace make.
      public function SelfTest(seeds:Array, spins:int, luck:int) : void
      {
         var out:Array = [];
         seeds = Bridge.plain(seeds);
         for (var s:int = 0; s < seeds.length; s++)
         {
            var machine:Slots = new Slots([2, 2, 2, 2, 2, 2, 2], luck, new Rng(uint(seeds[s])));
            for (var i:int = 0; i < spins; i++)
            {
               out.push(machine.spin().join(","));
            }
         }
         send("F3NV_CasinoSelfTest", "slots " + luck + " " + out.join(" "));
         var results:Array = [];
         for (s = 0; s < seeds.length; s++)
         {
            var wheel:Rng = new Rng(uint(seeds[s]));
            for (i = 0; i < spins; i++)
            {
               results.push(wheel.below(Roulette.POCKETS));
            }
         }
         send("F3NV_CasinoSelfTest", "roulette " + results.join(" ") + " " + Roulette.spotMasks());
         var rounds:Array = [];
         for (s = 0; s < seeds.length; s++)
         {
            var table:Blackjack = new Blackjack(100000, 5, 5, 4, 0.35, 1.5, false, luck, new Rng(uint(seeds[s])));
            for (i = 0; i < spins; i++)
            {
               rounds.push(table.roundText(table.play()));
            }
         }
         send("F3NV_CasinoSelfTest", "blackjack " + luck + " " + rounds.join(" "));
         send("F3NV_CasinoSelfTest", Caravan.trace(seeds, 3));
         var games:Array = [];
         for (s = 0; s < seeds.length; s++)
         {
            var game:Horseshoes = new Horseshoes(new Rng(uint(seeds[s])));
            for (i = 0; i < spins; i++)
            {
               games.push(game.playText());
            }
         }
         send("F3NV_CasinoSelfTest", "horseshoes " + games.join(" "));
      }

      // FO4's menu input: the controls the game maps keys and gamepad buttons to, as actions (Input).
      public function ProcessUserEvent(control:String, down:Boolean) : Boolean
      {
         if (!down)
         {
            send("F3NV_CasinoInput", "control " + control);
         }
         return input != null && input.control(control, down);
      }

      // The game's input device, when it says (Input follows the keys and controls otherwise).
      public function SetPlatform(platform:uint, ps3Switch:Boolean) : void
      {
         if (input != null)
         {
            input.setPlatform(platform);
         }
      }

      // One action from a key, a control or a hint: Back closes (not mid-round at blackjack; mid-game Caravan asks
      // to forfeit), the rest go to the open game; on the spike screen Accept pings.
      private function onAction(action:String, digit:int) : Boolean
      {
         if (action == Input.BACK && caravan != null && !caravan.canLeave())
         {
            return caravan.control(action);
         }
         if (action == Input.BACK)
         {
            if (blackjack == null || blackjack.canLeave())
            {
               close();
            }
            return true;
         }
         if (slots != null)
         {
            return slots.control(action);
         }
         if (roulette != null)
         {
            return roulette.control(action);
         }
         if (blackjack != null)
         {
            return blackjack.control(action);
         }
         if (caravan != null)
         {
            return caravan.control(action);
         }
         if (horseshoes != null)
         {
            return horseshoes.control(action);
         }
         if (scene != null)
         {
            return scene.control(action);
         }
         if (action == Input.ACCEPT)
         {
            ping();
            return true;
         }
         return false;
      }

      // A fresh screen, drawn in the player's HUD color (Theme.fromHud: F3NV.dll's HudColor, white without it),
      // with the hint bar along the bottom showing `hintList` (the games set theirs once open).
      private function newScreen(hintList:Array) : void
      {
         var dll:Object = bridge.natives("F3NV");
         var color:uint = Theme.fromHud(dll);
         send("F3NV_CasinoInput", "hud color " + color.toString(16) + (dll != null ? "" : " (no F3NV.dll)"));
         if (screen != null)
         {
            removeChild(screen);
         }
         screen = new Sprite();
         slots = null;
         roulette = null;
         blackjack = null;
         caravan = null;
         horseshoes = null;
         scene = null;
         back.visible = true;
         addChild(screen);
         if (input != null)
         {
            input.open();
            addChild(hints);
            hints.show(hintList || []);
         }
      }

      private function onStage(e:Event) : void
      {
         input = new Input(stage, onAction);
         input.log = function(text:String) : void { send("F3NV_CasinoInput", text); };
         hints = new HintBar(input);
         hints.x = 40;
         hints.y = HEIGHT - 36;
         Host.focus(this);
      }

      // A spike image loaded or failed: the log line the play check reads.
      private function onImage(image:Loader, loaded:Boolean) : void
      {
         var info:LoaderInfo = image.contentLoaderInfo;
         send("F3NV_CasinoSpikeImage", info.url + (loaded ? " shown " + info.width + "x" + info.height : " load failed"));
      }

      private function ping(e:Event = null) : void
      {
         pings++;
         statusText.text = "ping " + pings;
         send("F3NV_CasinoPing", pings);
      }

      private function close(e:Event = null) : void
      {
         send("F3NV_CasinoClose");
      }

      private function send(event:String, ... args) : void
      {
         bridge.send.apply(null, [event].concat(args));
      }
   }
}

package f3nv.crafting
{
   // The recipes F3NV_RecipeMenu.psc sends: what the list shows under each sub-category, whether one can be made
   // and how many times over. A recipe's flags: 1 its conditions pass (else it is not listed), 2 its skill is met.
   // Its needs: "ingredient:count" joined by ",", each ingredient its place in the ingredient lists.
   // See docs/fork/fo4_crafting_plan.md#built
   public class Recipes
   {
      public static const ALLOWED:int = 1;
      public static const SKILLED:int = 2;

      public var names:Array = [];
      public var tabs:Array = [];
      public var skills:Array = [];
      public var flags:Array = [];
      public var needs:Array = [];
      public var heldNames:Array = [];
      public var held:Array = [];

      // The first `count` of each recipe list, the first `formCount` of each ingredient list.
      public function Recipes(count:int, names:Array, tabs:Array, skills:Array, flags:Array, needs:Array,
                              formCount:int, heldNames:Array, held:Array)
      {
         super();
         this.names = names.slice(0, count);
         this.tabs = tabs.slice(0, count);
         this.skills = skills.slice(0, count);
         this.flags = flags.slice(0, count);
         this.needs = [];
         for (var i:int = 0; i < count; i++)
         {
            this.needs.push(parse(String(needs[i] || "")));
         }
         this.heldNames = heldNames.slice(0, formCount);
         this.held = held.slice(0, formCount);
      }

      // "a:b,c:d" as [[a, b], [c, d]].
      public static function parse(text:String) : Array
      {
         var out:Array = [];
         for each (var part:String in text != "" ? text.split(",") : [])
         {
            var pair:Array = part.split(":");
            out.push([int(pair[0]), int(pair[1])]);
         }
         return out;
      }

      // The sub-categories the listed recipes have, in their first recipe's order ("" left out).
      public function tabList() : Array
      {
         var out:Array = [];
         for (var i:int = 0; i < names.length; i++)
         {
            if (flags[i] & ALLOWED && tabs[i] != "" && out.indexOf(tabs[i]) < 0)
            {
               out.push(tabs[i]);
            }
         }
         return out;
      }

      // The listed recipes under sub-category `tab` ("" for all), as recipe indexes.
      public function listed(tab:String) : Array
      {
         var out:Array = [];
         for (var i:int = 0; i < names.length; i++)
         {
            if (flags[i] & ALLOWED && (tab == "" || tabs[i] == tab))
            {
               out.push(i);
            }
         }
         return out;
      }

      // How many times over recipe `i` can be made now: 0 without its skill, else what its ingredients allow.
      public function most(i:int) : int
      {
         if (!(flags[i] & SKILLED))
         {
            return 0;
         }
         var out:int = int.MAX_VALUE;
         for each (var need:Array in needs[i])
         {
            out = Math.min(out, need[1] > 0 ? Math.floor(int(held[need[0]]) / need[1]) : out);
         }
         return out == int.MAX_VALUE ? 1 : out;
      }

      // Recipe `i`'s ingredient lines: [name, held, needed] each.
      public function ingredients(i:int) : Array
      {
         var out:Array = [];
         for each (var need:Array in needs[i])
         {
            out.push([heldNames[need[0]], int(held[need[0]]), need[1]]);
         }
         return out;
      }
   }
}

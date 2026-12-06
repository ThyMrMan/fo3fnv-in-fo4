// Decompile the functions containing each address. Args: <out file> <address>...
//@category Analysis
import java.io.PrintWriter;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;

public class DecompileAt extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        try (PrintWriter out = new PrintWriter(args[0], "UTF-8")) {
            for (int i = 1; i < args.length; i++) {
                Function fn = getFunctionContaining(toAddr(Long.decode(args[i])));
                if (fn == null) {
                    out.println("// " + args[i] + ": no function");
                    continue;
                }
                DecompileResults r = decomp.decompileFunction(fn, 300, monitor);
                out.println("// " + args[i] + " in " + fn.getName() + " @ " + fn.getEntryPoint());
                out.println(r.decompileCompleted() ? r.getDecompiledFunction().getC()
                        : "// failed: " + r.getErrorMessage());
            }
        }
    }
}

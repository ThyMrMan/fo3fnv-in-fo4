// Pre-script for an import: turns off the Create Address Tables analyzer, which exhausts the heap on Fallout4.exe.
// See: docs/reference/python_tools.md#ghidra-decompile
import ghidra.app.script.GhidraScript;

public class DisableAddressTables extends GhidraScript {
    @Override
    public void run() throws Exception {
        setAnalysisOption(currentProgram, "Create Address Tables", "false");
    }
}

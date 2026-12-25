

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;
public class FuncList extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
                w.println(f.getEntryPoint().toString() + " " + f.getBody().getNumAddresses() + " " + f.getName());
            }
        }
    }
}

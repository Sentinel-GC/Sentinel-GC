


import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import java.io.*;
public class XRefs extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing lst = currentProgram.getListing();
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (int i = 1; i < a.length; i++) {
                Address t = toAddr(Long.parseLong(a[i].replace("0x", ""), 16));
                for (Reference r : currentProgram.getReferenceManager().getReferencesTo(t)) {
                    Function f = fm.getFunctionContaining(r.getFromAddress());
                    Instruction in = lst.getInstructionAt(r.getFromAddress());
                    w.println("X " + t + " " + r.getFromAddress() + " " + r.getReferenceType() + " "
                              + (f == null ? "-" : f.getEntryPoint().toString()) + " " + (in == null ? "" : in.toString()));
                }
            }
        }
    }
}

import ast 
import operator 
import logfire

class ASTCalculatorTool:
    """
    An isolated, AST-based mathematical evaluator.
    Safely computes LLM-generated math strings by strictly prohibiting unauthorised Python syntax, function calls, or system access.
    """
    def __init__(self):
        self.allowed_operators = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.Pow: operator.pow,
        }

    def _sanitise_expression(self, expression: str) -> str:
        """
        Strips markdown formatting or backticks if the LLM hallucinates a code block.
        """
        clean = expression.strip()
        if clean.startswith("```"):
            clean = "\n".join(clean.split("\n")[1:-1]).strip()
        return clean.strip("`'\"")
    
    def _evaluate_node(self, node: ast.expr) -> float:
        """
        The Recursive Tree Walker. Inspects every node and calculates the result manually.
        """
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        
        elif isinstance(node, ast.BinOp):
            left_val = self._evaluate_node(node.left)
            right_val = self._evaluate_node(node.right)

            op_type = type(node.op)

            if op_type in self.allowed_operators:
                return self.allowed_operators[op_type](left_val, right_val)
            else:
                raise ValueError(f"Unauthorised mathematical operator: {op_type.__name__}")
            
        elif isinstance(node, ast.UnaryOp):
            operand_val = self._evaluate_node(node.operand)
            op_type = type(node.op)

            if op_type == ast.USub:
                return -operand_val
            elif op_type == ast.UAdd:
                return +operand_val
            else:
                raise ValueError(f"Unauthorised unary operator: {op_type.__name__}")
            
        raise ValueError(f"Malicious or unsupported code node detected: {type(node).__name__}")
    
    def execute(self, expression: str) -> str:
        """
        Public entry point for the agent orchestrator.
        """
        clean_expr = self._sanitise_expression(expression)
        logfire.info("Evaluating math expression", expression=clean_expr)

        final_result: str

        try:
            with logfire.span("AST Math Evaluation", expression=clean_expr):
                tree = ast.parse(clean_expr, mode='eval')
                numeric_result = self._evaluate_node(tree.body)
                final_result = f"Calculation Result: {numeric_result}"

        except SyntaxError:
            logfire.error("LLM generated invalid math syntax", expression=clean_expr)
            final_result = "Error: Invalid mathematical syntax. Please provide a clean equation."

        except ZeroDivisionError:
            logfire.warning("Division by zero attempted", expression=clean_expr)
            final_result = "Error: Division by zero is mathematically undefined."

        except Exception as e:
            logfire.error("AST evaluation failed", error=str(e), expression=clean_expr)
            final_result = f"Error during calculation: {str(e)}"

        return final_result
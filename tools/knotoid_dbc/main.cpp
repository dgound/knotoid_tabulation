#include "DoubleBranchedCover.hh"

#include <cerrno>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

bool parse_int(const std::string &text, int &value)
{
  if (text.empty()) return false;
  errno = 0;
  char *end = nullptr;
  const long parsed = std::strtol(text.c_str(), &end, 10);
  if (errno == ERANGE || end != text.c_str() + text.size() ||
      parsed < std::numeric_limits<int>::min() ||
      parsed > std::numeric_limits<int>::max())
    return false;
  value = static_cast<int>(parsed);
  return true;
}

std::vector<int> parse_ints(const std::string &text, const char *field,
                            bool allow_empty)
{
  std::istringstream input(text);
  std::vector<int> values;
  std::string token;
  while (input >> token)
    {
      int value = 0;
      if (!parse_int(token, value))
        throw std::runtime_error(std::string("invalid integer in ") + field +
                                 ": " + token);
      values.push_back(value);
    }
  if (!allow_empty && values.empty())
    throw std::runtime_error(std::string("empty ") + field);
  return values;
}

std::vector<int> parse_signs(const std::string &text, bool empty_diagram)
{
  std::vector<int> signs;
  for (char sign : text)
    {
      if (sign == '+') signs.push_back(1);
      else if (sign == '-') signs.push_back(-1);
      else throw std::runtime_error("crossing signs must contain only '+' or '-'");
    }
  if (signs.empty() && !empty_diagram)
    throw std::runtime_error("empty crossing-sign field for nonempty diagram");
  return signs;
}

bool read_row(std::istream &input, std::string &line, std::size_t &line_number)
{
  if (!std::getline(input, line)) return false;
  ++line_number;
  if (!line.empty() && line.back() == '\r') line.pop_back();
  return true;
}

std::vector<std::string> split_three_columns(const std::string &line)
{
  const std::size_t first = line.find('\t');
  if (first == std::string::npos)
    throw std::runtime_error("expected exactly three tab-separated fields");
  const std::size_t second = line.find('\t', first + 1);
  if (second == std::string::npos || line.find('\t', second + 1) != std::string::npos)
    throw std::runtime_error("expected exactly three tab-separated fields");
  return {line.substr(0, first), line.substr(first + 1, second - first - 1),
          line.substr(second + 1)};
}

time_t parse_timeout(const std::string &text)
{
  int value = 0;
  if (!parse_int(text, value) || value < 0)
    throw std::runtime_error("timeout must be a nonnegative integer number of seconds");
  return static_cast<time_t>(value);
}

void usage(std::ostream &out)
{
  out << "Usage: knotoid_dbc_batch --input FILE --timeout SECONDS\n"
      << "Reads headerless raw planar generator TSV rows and writes one\n"
      << "'Polynomial: ...' line per input diagram. Timeout 0 means no timeout.\n";
}

} // namespace

int main(int argc, char **argv)
{
  std::string input_path;
  std::string timeout_text;
  for (int i = 1; i < argc; ++i)
    {
      const std::string arg(argv[i]);
      if (arg == "--help" || arg == "-h")
        {
          usage(std::cout);
          return 0;
        }
      if (arg == "--version")
        {
          std::cout << "knotoid_dbc_batch using Knoto-ID raw-Gauss DBC API (frontier)\n";
          return 0;
        }
      if ((arg == "--input" || arg == "--timeout") && i + 1 < argc)
        {
          const std::string value(argv[++i]);
          if (arg == "--input") input_path = value;
          else timeout_text = value;
          continue;
        }
      std::cerr << "ERROR: unexpected or incomplete argument: " << arg << "\n";
      usage(std::cerr);
      return 2;
    }
  if (input_path.empty() || timeout_text.empty())
    {
      std::cerr << "ERROR: --input and --timeout are required\n";
      usage(std::cerr);
      return 2;
    }

  try
    {
      const time_t timeout = parse_timeout(timeout_text);
      std::ifstream input(input_path.c_str());
      if (!input) throw std::runtime_error("cannot open input file: " + input_path);

      std::string line;
      std::size_t line_number = 0;
      while (read_row(input, line, line_number))
        {
          try
            {
              const std::vector<std::string> fields = line == "empty_diagram"
                ? std::vector<std::string>{"empty_diagram", "", ""}
                : split_three_columns(line);
              const bool empty_diagram = fields[0] == "empty_diagram";
              std::vector<int> gauss = empty_diagram
                ? std::vector<int>() : parse_ints(fields[0], "Gauss code", false);
              std::vector<int> signs = parse_signs(fields[1], empty_diagram);
              std::vector<int> outer = parse_ints(fields[2], "exterior arcs", true);
              if (empty_diagram)
                {
                  if (!signs.empty() || !outer.empty())
                    throw std::runtime_error("empty_diagram requires empty signs and arcs fields");
                  outer.push_back(0);
                }
              else if (gauss.size() != signs.size() * 2)
                throw std::runtime_error("Gauss visit count must be twice the crossing-sign count");
              for (int arc : outer)
                if (arc < 0 || static_cast<std::size_t>(arc) > gauss.size())
                  throw std::runtime_error("exterior arc label is outside 0..Gauss visit count");

              Polynomial polynomial;
              if (empty_diagram)
                polynomial = double_branched_cover_polynomial(
                  std::vector<int>(), std::vector<int>(), std::vector<int>{0},
                  timeout, "frontier");
              else
                {
                  PlanarDiagram diagram(true, false);
                  diagram.load_from_string_extended_gauss_code(
                    fields[0] + "\t" + fields[1] + "\t" + fields[2], false);
                  // Match the deterministic RI/RII simplification applied by
                  // the Knoto-ID CLI; no random Reidemeister III moves are used.
                  diagram.simplify();
                  if (diagram.get_nb_crossings(true) == 0)
                    polynomial = double_branched_cover_polynomial(
                      std::vector<int>(), std::vector<int>(), std::vector<int>{0},
                      timeout, "frontier");
                  else
                    polynomial = double_branched_cover_polynomial(
                      diagram, timeout, "frontier");
                }
              std::cout << "Polynomial: " << polynomial << "\n";
              if (!std::cout) throw std::runtime_error("failed to write polynomial output");
            }
          catch (const std::exception &e)
            {
              std::cerr << "ERROR: input row " << line_number << ": " << e.what() << "\n";
              return 1;
            }
        }
      if (input.bad()) throw std::runtime_error("error reading input file");
    }
  catch (const std::exception &e)
    {
      std::cerr << "ERROR: " << e.what() << "\n";
      return 1;
    }
  return 0;
}
